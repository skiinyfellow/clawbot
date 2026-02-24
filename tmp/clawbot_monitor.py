#!/usr/bin/env python3
"""
CLAWBOT Paper Trading Monitor
Strategy: Ghost to the Post (Swing High=SHORT, Swing Low=LONG)
Supports BOTH Gate.io AND Bitget for comparison
"""

import ccxt
import pandas as pd
import numpy as np
from datetime import datetime
import json
import os
import requests

# ============ EXCHANGE SETUP ============

# Gate.io (existing)
gate = None
try:
    gate = ccxt.gate({'enableRateLimit': True})
except:
    pass

# Bitget (new)
bitget = None
try:
    bitget = ccxt.bitget({'enableRateLimit': True})
except:
    pass

def fetch_realtime_ohlcv(symbol, exchange_name='gate', timeframe='5m', limit=200):
    """Fetch real-time OHLCV from specified exchange"""

    # Symbol mappings for each exchange
    gate_crypto = {
        'BTC-USD': ('BTC/USDT', gate),
        'ETH-USD': ('ETH/USDT', gate),
        'SOL': ('SOL/USDT', gate),
        'XRP': ('XRP/USDT', gate),
    }
    gate_stocks = {
        'QQQ': ('QQQX/USDT', gate),
        'SPY': ('SPYX/USDT', gate),
        'TSLA': ('TSLAON/USDT', gate),
    }

    bitget_crypto = {
        'BTC-USD': ('BTC/USDT', bitget),
        'ETH-USD': ('ETH/USDT', bitget),
        'SOL': ('SOL/USDT', bitget),
        'XRP': ('XRP/USDT', bitget),
    }
    bitget_stocks = {
        'QQQ': ('QQQ/USDT:USDT', bitget),  # Real QQQ on Bitget
        'SPY': ('SPY/USDT:USDT', bitget),  # Real SPY on Bitget
    }

    # Select exchange
    if exchange_name == 'bitget':
        crypto = bitget_crypto
        stocks = bitget_stocks
    else:
        crypto = gate_crypto
        stocks = gate_stocks

    # Find symbol
    if symbol in crypto:
        sym, exchange = crypto[symbol]
    elif symbol in stocks:
        sym, exchange = stocks[symbol]
    else:
        sym = symbol if '/' in symbol else f"{symbol}/USDT"
        exchange = gate if exchange_name == 'gate' else bitget

    try:
        if exchange:
            ohlcv = exchange.fetch_ohlcv(sym, timeframe, limit=limit)
            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            return df
    except Exception as e:
        log(f"[{exchange_name}] Fetch error for {symbol}: {e}")

    return None

# ============ CONFIGURATION ============

SYMBOLS = ['BTC-USD', 'QQQ', 'SPY']  # All symbols
TIMEFRAME = '5m'
CAPITAL = 100
RISK_PCT = 0.05         # 5% risk per trade
RR_MULTIPLIER = 2        # 2:1 Risk:Reward
ATR_PERIOD = 14
CHECK_INTERVAL = 15      # Check every 15 seconds

# Exchange fees
GATE_FEE = 0.002         # Gate: 0.2%
BITGET_FEE = 0.001       # Bitget: 0.1%
SPREAD_PCT = 0.0003      # Spread buffer

# Telegram
TELEGRAM_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID')

# Data files
GATE_DATA_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_paper_trades.json'
BITGET_DATA_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_bitget_trades.json'
LOG_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_monitor.log'

def send_telegram(msg):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, json={'chat_id': TELEGRAM_CHAT_ID, 'text': msg, 'parse_mode': 'HTML'}, timeout=10)
    except Exception as e:
        log(f"Telegram error: {e}")

def log(msg):
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{timestamp}] {msg}"
    print(line)
    with open(LOG_FILE, 'a') as f:
        f.write(line + '\n')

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
    """Detect swing highs and lows (10 candles left + 10 right)"""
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

def load_trades(data_file):
    if os.path.exists(data_file):
        with open(data_file, 'r') as f:
            return json.load(f)
    return {'trades': [], 'capital': CAPITAL, 'start_time': datetime.now().isoformat()}

def save_trades(data, data_file):
    with open(data_file, 'w') as f:
        json.dump(data, f, indent=2, default=str)

def check_symbol(symbol, exchange_name='gate'):
    """Check for swing signals"""
    try:
        df = fetch_realtime_ohlcv(symbol, exchange_name, '5m', limit=200)

        if df is None or len(df) < 30:
            return None, "No data"

        df['atr'] = get_atr(df, ATR_PERIOD)
        signals = detect_swing_high_low(df)

        if not signals:
            return None, "No signals"

        latest = df.iloc[-1]
        last_sig = signals[-1]
        sig_type, idx, sig_price, timestamp = last_sig

        return {
            'symbol': symbol,
            'type': sig_type,
            'price': sig_price,
            'timestamp': str(timestamp),
            'current_price': latest['close'],
            'atr': latest['atr'],
            'high': latest['high'],
            'low': latest['low']
        }, None

    except Exception as e:
        return None, str(e)

def trade_on_signal(symbol, exchange_name, data_file, fee_pct):
    """Execute a trade on the specified exchange"""
    signal_info, error = check_symbol(symbol, exchange_name)

    if error:
        return error

    data = load_trades(data_file)

    # Check for open position
    open_positions = [t for t in data['trades'] if t.get('status') == 'OPEN' and t.get('symbol') == symbol]
    has_open = len(open_positions) > 0

    if has_open:
        existing = open_positions[0]
        current = signal_info['current_price']

        if existing['status'] == 'OPEN':
            if existing['direction'] == 'SHORT':
                if current >= existing['stop']:
                    existing['status'] = 'STOPPED'
                    existing['close_time'] = datetime.now().isoformat()
                    existing['close_price'] = current
                    existing['pnl_pct'] = -RISK_PCT * 100
                    data['capital'] = data['capital'] * (1 - RISK_PCT)
                    log(f"[{exchange_name}] {symbol} SHORT STOPPED at ${current:.2f}")
                    save_trades(data, data_file)
                    return "stopped"
                elif current <= existing['target']:
                    existing['status'] = 'TAKE_PROFIT'
                    existing['close_time'] = datetime.now().isoformat()
                    existing['close_price'] = current
                    existing['pnl_pct'] = RISK_PCT * 100 * RR_MULTIPLIER
                    data['capital'] = data['capital'] * (1 + RISK_PCT * RR_MULTIPLIER)
                    log(f"[{exchange_name}] {symbol} SHORT TARGET HIT at ${current:.2f}")
                    save_trades(data, data_file)
                    return "won"
            else:  # LONG
                if current <= existing['stop']:
                    existing['status'] = 'STOPPED'
                    existing['close_time'] = datetime.now().isoformat()
                    existing['close_price'] = current
                    existing['pnl_pct'] = -RISK_PCT * 100
                    data['capital'] = data['capital'] * (1 - RISK_PCT)
                    log(f"[{exchange_name}] {symbol} LONG STOPPED at ${current:.2f}")
                    save_trades(data, data_file)
                    return "stopped"
                elif current >= existing['target']:
                    existing['status'] = 'TAKE_PROFIT'
                    existing['close_time'] = datetime.now().isoformat()
                    existing['close_price'] = current
                    existing['pnl_pct'] = RISK_PCT * 100 * RR_MULTIPLIER
                    data['capital'] = data['capital'] * (1 + RISK_PCT * RR_MULTIPLIER)
                    log(f"[{exchange_name}] {symbol} LONG TARGET HIT at ${current:.2f}")
                    save_trades(data, data_file)
                    return "won"

        return "holding"

    # Open new position
    log(f"[{exchange_name}] *** NEW SIGNAL: {symbol} {signal_info['type']} ***")

    if signal_info['type'] == 'SWING_HIGH':
        direction = 'SHORT'
        entry = signal_info['current_price'] * (1 + SPREAD_PCT + fee_pct)
        stop = entry + signal_info['atr']
        target = entry - signal_info['atr'] * RR_MULTIPLIER
    else:
        direction = 'LONG'
        entry = signal_info['current_price'] * (1 + SPREAD_PCT + fee_pct)
        stop = entry - signal_info['atr']
        target = entry + signal_info['atr'] * RR_MULTIPLIER

    risk_amount = data['capital'] * RISK_PCT
    position_size = risk_amount / abs(entry - stop)

    log(f"[{exchange_name}] {symbol} {direction} | Entry: ${entry:.2f} | Stop: ${stop:.2f} | Target: ${target:.2f}")

    trade = {
        'time': datetime.now().isoformat(),
        'symbol': symbol,
        'type': signal_info['type'],
        'direction': direction,
        'entry': entry,
        'stop': stop,
        'target': target,
        'position_size': position_size,
        'exchange': exchange_name,
        'status': 'OPEN'
    }
    data['trades'].append(trade)
    save_trades(data, data_file)

    return "opened"

def calc_stats(trades):
    """Calculate detailed stats including DD and streaks"""
    closed = [t for t in trades if t.get('status') in ['STOPPED', 'TAKE_PROFIT']]
    if not closed:
        return {'wins': 0, 'losses': 0, 'wr': 0, 'dd': 0, 'max_win_streak': 0, 'max_loss_streak': 0, 'closed': 0}

    wins = len([t for t in closed if t.get('pnl_pct', 0) > 0])
    losses = len(closed) - wins

    # Streaks
    current = 0
    max_win = 0
    max_loss = 0
    for t in closed:
        if t.get('pnl_pct', 0) > 0:
            current = current + 1 if current > 0 else 1
            max_win = max(max_win, current)
        else:
            current = current - 1 if current < 0 else -1
            max_loss = max(max_loss, abs(current))

    # Drawdown
    peak = 100
    running = 100
    max_dd = 0
    for t in closed:
        pnl = t.get('pnl_pct', 0)
        running = running * (1 + pnl/100)
        if running > peak:
            peak = running
        dd = (peak - running) / peak * 100
        max_dd = max(max_dd, dd)

    return {'wins': wins, 'losses': losses, 'wr': wins/len(closed)*100, 'dd': max_dd, 'max_win_streak': max_win, 'max_loss_streak': max_loss, 'closed': len(closed)}

def get_status_summary():
    """Get combined status from both exchanges"""
    gate_data = load_trades(GATE_DATA_FILE)
    bitget_data = load_trades(BITGET_DATA_FILE)

    gate_s = calc_stats(gate_data.get('trades', []))
    bitget_s = calc_stats(bitget_data.get('trades', []))

    gate_pnl = gate_data['capital'] - CAPITAL
    gate_pnl_pct = (gate_pnl / CAPITAL) * 100
    bitget_pnl = bitget_data['capital'] - CAPITAL
    bitget_pnl_pct = (bitget_pnl / CAPITAL) * 100
    total_pnl = gate_pnl + bitget_pnl
    total_pnl_pct = (total_pnl / (CAPITAL * 2)) * 100

    msg = f"""📊 CLAWBOT COMPARISON (5-min update)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
GATE.IO
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PnL: ${gate_pnl:.2f} ({gate_pnl_pct:+.1f}%)
Trades: {len(gate_data['trades'])} | Closed: {gate_s['closed']}
Wins: {gate_s['wins']} | Losses: {gate_s['losses']}
Win Rate: {gate_s['wr']:.1f}%
Max DD: {gate_s['dd']:.1f}%
Max Win Streak: {gate_s['max_win_streak']}
Max Loss Streak: {gate_s['max_loss_streak']}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
BITGET
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PnL: ${bitget_pnl:.2f} ({bitget_pnl_pct:+.1f}%)
Trades: {len(bitget_data['trades'])} | Closed: {bitget_s['closed']}
Wins: {bitget_s['wins']} | Losses: {bitget_s['losses']}
Win Rate: {bitget_s['wr']:.1f}%
Max DD: {bitget_s['dd']:.1f}%
Max Win Streak: {bitget_s['max_win_streak']}
Max Loss Streak: {bitget_s['max_loss_streak']}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
TOTAL PnL: ${total_pnl:.2f} ({total_pnl_pct:+.1f}%)

Risk: {RISK_PCT*100:.0f}% | RR: 1:{RR_MULTIPLIER}
🤖 CLAWBOT - Paper Trading
"""

    return msg

def main():
    log("=" * 60)
    log("CLAWBOT PAPER TRADING - GATE + BITGET")
    log(f"Symbols: {SYMBOLS}")
    log(f"Risk: {RISK_PCT*100}% | RR: 1:{RR_MULTIPLIER}")
    log("=" * 60)

    # Initialize Bitget file if not exists
    if not os.path.exists(BITGET_DATA_FILE):
        save_trades({'trades': [], 'capital': CAPITAL, 'start_time': datetime.now().isoformat()}, BITGET_DATA_FILE)

    last_status = datetime.now()

    while True:
        log("-" * 40)
        log(f"Checking... {datetime.now().strftime('%H:%M:%S')}")

        # Trade GATE.IO
        for symbol in SYMBOLS:
            result = trade_on_signal(symbol, 'gate', GATE_DATA_FILE, GATE_FEE)
            if result in ['opened', 'won', 'stopped']:
                log(f"[GATE] {symbol}: {result}")

        # Trade BITGET
        for symbol in SYMBOLS:
            result = trade_on_signal(symbol, 'bitget', BITGET_DATA_FILE, BITGET_FEE)
            if result in ['opened', 'won', 'stopped']:
                log(f"[BITGET] {symbol}: {result}")

        # Send status every 30 minutes
        if (datetime.now() - last_status).total_seconds() >= 300:
            send_telegram(get_status_summary())
            last_status = datetime.now()

        import time
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()
