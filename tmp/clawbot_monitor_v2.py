#!/usr/bin/env python3
"""CLAWBOT Paper Trading Monitor - Robust Version"""

import ccxt
import pandas as pd
import json
import os
import sys
import time
import requests
from datetime import datetime

# ===== CONFIG =====
SYMBOLS = ['BTC-USD', 'QQQ', 'TSLA', 'SOL', 'ETH', 'XRP']
TIMEFRAME = '5m'
CAPITAL = 100
RISK_PCT = 0.01  # 1% risk
RR_MULTIPLIER = 3
ATR_PERIOD = 14
CHECK_INTERVAL = 15
SLIPPAGE_BUFFER = 0.001

EXCHANGE = 'gate'
FEE_PCT = 0.002
SPREAD_PCT = 0.0003

REPORT_MINUTES = 999999
TELEGRAM_TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
TELEGRAM_CHAT_ID = '5284661901'
DATA_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_paper_trades.json'

# Initialize exchanges
kucoin = ccxt.kucoin({'enableRateLimit': True})
gate = ccxt.gate({'enableRateLimit': True})

def send_telegram(msg):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": msg}, timeout=10)
    except:
        pass

def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)

def load_trades():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r') as f:
            return json.load(f)
    return {'trades': [], 'capital': CAPITAL, 'start_time': datetime.now().isoformat()}

def save_trades(data):
    with open(DATA_FILE, 'w') as f:
        json.dump(data, f, indent=2)

def get_atr(df, period=14):
    tr1 = df['high'] - df['low']
    tr2 = abs(df['high'] - df['close'].shift(1))
    tr3 = abs(df['low'] - df['close'].shift(1))
    return pd.concat([tr1, tr2, tr3], axis=1).max(axis=1).rolling(period).mean()

def fetch_ohlcv(symbol, timeframe, limit=200):
    crypto_symbols = {'BTC-USD': ('BTC/USDT', kucoin), 'ETH-USD': ('ETH/USDT', kucoin), 'SOL': ('SOL/USDT', gate), 'XRP': ('XRP/USDT', gate)}
    stock_symbols = {'QQQ': ('QQQX/USDT', gate), 'TSLA': ('TSLAON/USDT', gate)}

    if symbol in crypto_symbols:
        sym, exchange = crypto_symbols[symbol]
    elif symbol in stock_symbols:
        sym, exchange = stock_symbols[symbol]
    else:
        sym = f"{symbol}/USDT"
        exchange = gate

    try:
        ohlcv = exchange.fetch_ohlcv(sym, timeframe, limit=limit)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df.set_index('timestamp', inplace=True)
        return df
    except Exception as e:
        return None

def detect_swings(df):
    df = df.copy()
    df['swing'] = None
    for i in range(10, len(df) - 10):
        if df['high'].iloc[i] >= df['high'].iloc[i-10:i].max() and df['high'].iloc[i] >= df['high'].iloc[i+1:i+11].max():
            df.iloc[i, df.columns.get_loc('swing')] = 'SWING_HIGH'
        if df['low'].iloc[i] <= df['low'].iloc[i-10:i].min() and df['low'].iloc[i] <= df['low'].iloc[i+1:i+11].min():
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

def main():
    log("="*50)
    log("CLAWBOT PAPER TRADING STARTED")
    log(f"Symbols: {SYMBOLS}")
    log(f"Risk: {RISK_PCT*100}%")
    log("="*50)

    send_telegram("🤖 CLAWBOT Started\n\n" + f"Symbols: {len(SYMBOLS)}\nRisk: {RISK_PCT*100}%")

    data = load_trades()
    last_heartbeat = datetime.now()
    waiting_for_close = False

    # Check for open positions on startup
    open_on_startup = [t for t in data['trades'] if t.get('status') == 'OPEN']
    if open_on_startup:
        waiting_for_close = True
        log(f"Found {len(open_on_startup)} open position(s)")
        send_telegram(f"🔄 Reconnected\n\nOpen positions: {len(open_on_startup)}")

    while True:
        try:
            for symbol in SYMBOLS:
                signal_info, error = check_symbol(symbol)

                # Check open positions FIRST
                open_positions = [t for t in data['trades'] if t.get('status') == 'OPEN' and t.get('symbol') == symbol]

                if open_positions and signal_info:
                    existing = open_positions[0]
                    current = signal_info['current_price']

                    if existing['status'] == 'OPEN':
                        if existing['direction'] == 'SHORT':
                            if current >= existing['stop']:
                                existing['status'] = 'STOPPED'
                                existing['close_time'] = datetime.now().isoformat()
                                existing['close_price'] = current
                                existing['pnl_pct'] = -RISK_PCT * 100
                                data['capital'] *= (1 - RISK_PCT)
                                log(f"🔴 {symbol} SHORT STOPPED")
                                send_telegram(f"🔴 {symbol} STOPPED\nP&L: -{RISK_PCT*100}%")
                                save_trades(data)
                                waiting_for_close = False
                            elif current <= existing['target']:
                                existing['status'] = 'TAKE_PROFIT'
                                existing['close_time'] = datetime.now().isoformat()
                                existing['close_price'] = current
                                existing['pnl_pct'] = RISK_PCT * 100 * RR_MULTIPLIER
                                data['capital'] *= (1 + RISK_PCT * RR_MULTIPLIER)
                                log(f"🟢 {symbol} SHORT TARGET HIT")
                                send_telegram(f"🟢 {symbol} TARGET HIT\nP&L: +{RISK_PCT*100*RR_MULTIPLIER}%")
                                save_trades(data)
                                waiting_for_close = False
                        else:  # LONG
                            if current <= existing['stop']:
                                existing['status'] = 'STOPPED'
                                existing['close_time'] = datetime.now().isoformat()
                                existing['close_price'] = current
                                existing['pnl_pct'] = -RISK_PCT * 100
                                data['capital'] *= (1 - RISK_PCT)
                                log(f"🔴 {symbol} LONG STOPPED")
                                send_telegram(f"🔴 {symbol} STOPPED\nP&L: -{RISK_PCT*100}%")
                                save_trades(data)
                                waiting_for_close = False
                            elif current >= existing['target']:
                                existing['status'] = 'TAKE_PROFIT'
                                existing['close_time'] = datetime.now().isoformat()
                                existing['close_price'] = current
                                existing['pnl_pct'] = RISK_PCT * 100 * RR_MULTIPLIER
                                data['capital'] *= (1 + RISK_PCT * RR_MULTIPLIER)
                                log(f"🟢 {symbol} LONG TARGET HIT")
                                send_telegram(f"🟢 {symbol} TARGET HIT\nP&L: +{RISK_PCT*100*RR_MULTIPLIER}%")
                                save_trades(data)
                                waiting_for_close = False

                # Then check for new signals (if no open position)
                if not waiting_for_close and signal_info and not open_positions:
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

                    trade = {
                        'time': datetime.now().isoformat(),
                        'symbol': symbol,
                        'type': signal_info['type'],
                        'direction': direction,
                        'entry': entry,
                        'stop': stop,
                        'target': target,
                        'position_size': position_size,
                        'status': 'OPEN'
                    }
                    data['trades'].append(trade)
                    save_trades(data)

                    log(f"🟢 {symbol} {direction} @ ${entry:.2f}")
                    send_telegram(f"🟢 {symbol} {direction}\nEntry: ${entry:.2f}\nStop: ${stop:.2f}\nTarget: ${target:.2f}")

                    waiting_for_close = True

            # Heartbeat every 15 min
            if (datetime.now() - last_heartbeat).total_seconds() >= 900:
                open_now = [t for t in data['trades'] if t.get('status') == 'OPEN']
                send_telegram(f"💓 Heartbeat\nCapital: ${data['capital']:.2f}\nOpen: {len(open_now)}")
                last_heartbeat = datetime.now()

            time.sleep(CHECK_INTERVAL)

        except Exception as e:
            log(f"Error: {e}")
            time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()
