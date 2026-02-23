#!/usr/bin/env python3
"""CLAWBOT Paper Trading Monitor - Robust Version"""

import ccxt
import pandas as pd
import json
import os
import sys
import time
import requests
import traceback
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
CONFIG_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_settings.json'

PAUSED = False
PAUSE_UNTIL = None
UPDATE_OFFSET_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/telegram_offset.txt'

def load_settings():
    """Load settings from config file"""
    global SYMBOLS, RISK_PCT, RR_MULTIPLIER
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r') as f:
                settings = json.load(f)
                SYMBOLS = settings.get('symbols', SYMBOLS)
                RISK_PCT = settings.get('risk_pct', RISK_PCT)
                RR_MULTIPLIER = settings.get('rr_multiplier', RR_MULTIPLIER)
        except:
            pass

def save_settings():
    """Save settings to config file"""
    with open(CONFIG_FILE, 'w') as f:
        json.dump({
            'symbols': SYMBOLS,
            'risk_pct': RISK_PCT,
            'rr_multiplier': RR_MULTIPLIER
        }, f)

def get_update_offset():
    if os.path.exists(UPDATE_OFFSET_FILE):
        with open(UPDATE_OFFSET_FILE) as f:
            return int(f.read().strip())
    return None

def set_update_offset(offset):
    with open(UPDATE_OFFSET_FILE, 'w') as f:
        f.write(str(offset))

# Initialize exchanges
kucoin = ccxt.kucoin({'enableRateLimit': True})
gate = ccxt.gate({'enableRateLimit': True})

# Symbol mappings
crypto_symbols = {'BTC-USD': ('BTC/USDT', kucoin), 'ETH-USD': ('ETH/USDT', kucoin), 'SOL': ('SOL/USDT', gate), 'XRP': ('XRP/USDT', gate)}
stock_symbols = {'QQQ': ('QQQX/USDT', gate), 'TSLA': ('TSLAON/USDT', gate)}

def send_telegram(msg):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        log(f"Sending TG: {msg[:50]}...")
        requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": msg}, timeout=10)
    except Exception as e:
        log(f"TG Error: {e}")

def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)

# === COMMAND HANDLERS ===
def handle_command(text):
    global SYMBOLS, RISK_PCT, RR_MULTIPLIER, PAUSED, PAUSE_UNTIL
    data = load_trades()
    parts = text.strip().split()
    cmd = parts[0].lower() if parts else ''

    if cmd == '/summary':
        open_pos = [t for t in data['trades'] if t.get('status') == 'OPEN']
        wins = len([t for t in data['trades'] if t.get('status') == 'TAKE_PROFIT'])
        losses = len([t for t in data['trades'] if t.get('status') == 'STOPPED'])
        msg = f'''📊 SUMMARY

Capital: ${data.get('capital', 100):.2f}
Risk: {RISK_PCT*100}% | RR: 1:{RR_MULTIPLIER}
Symbols: {', '.join(SYMBOLS)}

Trades: {len(data['trades'])} | Wins: {wins} | Losses: {losses}
Open Positions: {len(open_pos)}
Status: {'PAUSED' if PAUSED else 'ACTIVE'}'''
        send_telegram(msg)

    elif cmd == '/report':
        open_pos = [t for t in data['trades'] if t.get('status') == 'OPEN']
        wins = [t for t in data['trades'] if t.get('status') == 'TAKE_PROFIT']
        losses = [t for t in data['trades'] if t.get('status') == 'STOPPED']
        total = len(wins) + len(losses)
        wr = len(wins) / total * 100 if total > 0 else 0
        avg_win = sum(t.get('pnl_pct', 0) for t in wins) / len(wins) if wins else 0
        avg_loss = sum(t.get('pnl_pct', 0) for t in losses) / len(losses) if losses else 0

        msg = f'''📊 CLAWBOT PORTFOLIO REPORT

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💰 CAPITAL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Started: $100
Current: ${data.get('capital', 100):.2f}
Return: {data.get('capital', 100) - 100:+.0f}%

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📈 TRADING STATS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Total Trades: {total}
Wins: {len(wins)} | Losses: {len(losses)} | Open: {len(open_pos)}
Win Rate: {wr:.1f}%

Avg Win: +{avg_win:.1f}%
Avg Loss: {avg_loss:.1f}%

Risk: {RISK_PCT*100:.0f}% | RR: 1:{RR_MULTIPLIER}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT Ghost to the Post Strategy
'''
        send_telegram(msg)

    elif cmd == '/pause':
        PAUSED = True
        PAUSE_UNTIL = time.time() + 3600
        send_telegram("⏸️ Trading paused for 1 hour")

    elif cmd == '/resume':
        PAUSED = False
        PAUSE_UNTIL = None
        send_telegram("▶️ Trading resumed")

    elif cmd == '/positions':
        log("Handling /positions")
        open_pos = [t for t in data['trades'] if t.get('status') == 'OPEN']
        if not open_pos:
            log("No open positions - sending telegram")
            send_telegram("No open positions")
        else:
            msg = "📊 OPEN POSITIONS\n\n"
            total_unrealized = 0
            for p in open_pos:
                # Get current price
                sym = p['symbol']
                ccxt_sym, exch = None, None
                if sym in crypto_symbols:
                    ccxt_sym, exch = crypto_symbols[sym]
                elif sym in stock_symbols:
                    ccxt_sym, exch = stock_symbols[sym]
                current_price = p['entry']
                if ccxt_sym:
                    try:
                        ticker = exch.fetch_ticker(ccxt_sym)
                        current_price = ticker['last']
                    except:
                        pass

                # Calculate unrealized PnL
                if p['direction'] == 'LONG':
                    pnl_pct = (current_price - p['entry']) / p['entry'] * 100
                    unrealized = (current_price - p['entry']) * p['position_size']
                else:
                    pnl_pct = (p['entry'] - current_price) / p['entry'] * 100
                    unrealized = (p['entry'] - current_price) * p['position_size']

                total_unrealized += unrealized

                emoji = "🟢" if pnl_pct >= 0 else "🔴"
                msg += f"{p['symbol']} {p['direction']}\n"
                msg += f"Entry: ${p['entry']:.2f} | Now: ${current_price:.2f}\n"
                msg += f"{emoji} P&L: {pnl_pct:+.2f}%\n"
                msg += f"Stop: ${p['stop']:.2f} | Target: ${p['target']:.2f}\n\n"

            msg += f"Total Unrealized: ${total_unrealized:+.2f}"
            send_telegram(msg)

    elif cmd == '/risk':
        if len(parts) > 1:
            try:
                new_risk = float(parts[1]) / 100
                RISK_PCT = new_risk
                save_settings()
                send_telegram(f"✅ Risk changed to {parts[1]}%")
            except:
                send_telegram("Usage: /risk 5 (for 5%)")
        else:
            send_telegram(f"Current risk: {RISK_PCT*100}%")

    elif cmd == '/rr':
        if len(parts) > 1:
            try:
                RR_MULTIPLIER = float(parts[1])
                save_settings()
                send_telegram(f"✅ RR changed to 1:{parts[1]}")
            except:
                send_telegram("Usage: /rr 3 (for 1:3)")
        else:
            send_telegram(f"Current RR: 1:{RR_MULTIPLIER}")

    elif cmd == '/add':
        if len(parts) > 1:
            sym = parts[1].upper()
            if sym not in SYMBOLS:
                SYMBOLS.append(sym)
                save_settings()
                send_telegram(f"✅ Added {sym}")
            else:
                send_telegram(f"{sym} already in list")
        else:
            send_telegram("Usage: /add BTC")

    elif cmd == '/remove':
        if len(parts) > 1:
            sym = parts[1].upper()
            if sym in SYMBOLS:
                SYMBOLS.remove(sym)
                save_settings()
                send_telegram(f"✅ Removed {sym}")
            else:
                send_telegram(f"{sym} not in list")
        else:
            send_telegram("Usage: /remove BTC")

def check_commands():
    global PAUSED, PAUSE_UNTIL, RISK_PCT, RR_MULTIPLIER
    if PAUSE_UNTIL and time.time() > PAUSE_UNTIL:
        PAUSED = False
        PAUSE_UNTIL = None
        send_telegram("▶️ Auto-resumed after 1 hour pause")

    try:
        offset = get_update_offset()
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates?timeout=1"
        if offset:
            url += f"&offset={offset}"
        resp = requests.get(url, timeout=5).json()

        if resp.get('ok') and resp.get('result'):
            for u in resp.get('result', []):
                upd_id = u.get('update_id', 0)
                log(f"Telegram update: {upd_id}")
                set_update_offset(upd_id + 1)

                # Handle text commands
                msg = u.get('message', {}).get('text', '')
                if msg.startswith('/'):
                    log(f"Processing command: {msg}")
                    try:
                        handle_command(msg)
                    except Exception as e:
                        log(f"Command error: {e}")
                        send_telegram(f"Error: {e}")

                # Handle callback buttons
                cb = u.get('callback_query', {})
                if cb:
                    data = cb.get('data', '')
                    if data == 'summary':
                        handle_command('/summary')
                    elif data == 'pause':
                        PAUSED = True
                        PAUSE_UNTIL = time.time() + 3600
                        send_telegram("⏸️ Paused 1hr")
                    elif data == 'resume':
                        PAUSED = False
                        PAUSE_UNTIL = None
                        send_telegram("▶️ Resumed")
                    elif data == 'positions':
                        handle_command('/positions')
                    elif data == 'risk_up':
                        RISK_PCT = min(0.25, RISK_PCT + 0.01)
                        send_telegram(f"📈 Risk: {RISK_PCT*100}%")
                    elif data == 'risk_down':
                        RISK_PCT = max(0.01, RISK_PCT - 0.01)
                        send_telegram(f"📉 Risk: {RISK_PCT*100}%")
                    elif data == 'rr_up':
                        RR_MULTIPLIER = min(10, RR_MULTIPLIER + 1)
                        send_telegram(f"🔄 RR: 1:{RR_MULTIPLIER}")

                    # Answer callback
                    cb_id = cb.get('id')
                    try:
                        requests.post(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/answerCallbackQuery", json={"callback_query_id": cb_id}, timeout=3)
                    except:
                        pass
    except Exception as e:
        log(f"Command check error: {e}")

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
    # Ghost to the Post Strategy
    i = len(df) - 1
    if i < 20:
        return df
    if df['high'].iloc[i] >= df['high'].iloc[i-20:i+1].max():
        df.iloc[i, df.columns.get_loc('swing')] = 'SWING_HIGH'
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

        swing = df.iloc[-1]['swing']
        log(f"  {symbol} swing: {swing}")

        if swing:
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
    global PAUSED, PAUSE_UNTIL
    load_settings()  # Load saved settings

    log("="*50)
    log("CLAWBOT PAPER TRADING STARTED")
    log(f"Symbols: {SYMBOLS}")
    log(f"Risk: {RISK_PCT*100}%")
    log("="*50)
    sys.stdout.flush()

    send_telegram("🤖 CLAWBOT Started\n\n" + f"Symbols: {len(SYMBOLS)}\nRisk: {RISK_PCT*100}%")

    data = load_trades()
    log(f"Loaded {len(data['trades'])} trades, capital: ${data.get('capital', 100):.2f}")
    sys.stdout.flush()
    last_heartbeat = datetime.now()

    # Check for open positions on startup
    open_on_startup = [t for t in data['trades'] if t.get('status') == 'OPEN']
    if open_on_startup:
        log(f"Found {len(open_on_startup)} open position(s)")
        send_telegram(f"🔄 Reconnected\n\nOpen positions: {len(open_on_startup)}")

    while True:
        try:
            # Check for Telegram commands
            check_commands()

            # Explicit flush
            sys.stdout.flush()

            # Heartbeat log every 30 minutes
            if int(time.time()) % 1800 < CHECK_INTERVAL:
                log(f"HEARTBEAT - Capital: ${data.get('capital', 100):.2f}")
                sys.stdout.flush()

            if PAUSED:
                time.sleep(CHECK_INTERVAL)
                continue

            # FIRST: Check if ANY symbol has an open position (global check)
            any_open_positions = [t for t in data['trades'] if t.get('status') == 'OPEN']

            for symbol in SYMBOLS:
                log(f"Checking {symbol}...")
                sys.stdout.flush()
                signal_info, error = check_symbol(symbol)

                # Check open positions FIRST (regardless of signal)
                open_positions = [t for t in data['trades'] if t.get('status') == 'OPEN' and t.get('symbol') == symbol]

                if open_positions:
                    existing = open_positions[0]
                    # Get current price - use signal price if available, otherwise fetch
                    if signal_info:
                        current = signal_info['current_price']
                    else:
                        # Fetch current price directly
                        try:
                            if symbol in crypto_symbols:
                                cc, ex = crypto_symbols[symbol]
                            elif symbol in stock_symbols:
                                cc, ex = stock_symbols[symbol]
                            current = ex.fetch_ticker(cc)['last']
                        except:
                            time.sleep(CHECK_INTERVAL)
                            continue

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
                                # Re-check for any open positions after closing
                                any_open_positions = [t for t in data['trades'] if t.get('status') == 'OPEN']
                            elif current <= existing['target']:
                                existing['status'] = 'TAKE_PROFIT'
                                existing['close_time'] = datetime.now().isoformat()
                                existing['close_price'] = current
                                existing['pnl_pct'] = RISK_PCT * 100 * RR_MULTIPLIER
                                data['capital'] *= (1 + RISK_PCT * RR_MULTIPLIER)
                                log(f"🟢 {symbol} SHORT TARGET HIT")
                                send_telegram(f"🟢 {symbol} TARGET HIT\nP&L: +{RISK_PCT*100*RR_MULTIPLIER}%")
                                save_trades(data)
                                any_open_positions = [t for t in data['trades'] if t.get('status') == 'OPEN']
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
                                any_open_positions = [t for t in data['trades'] if t.get('status') == 'OPEN']
                            elif current >= existing['target']:
                                existing['status'] = 'TAKE_PROFIT'
                                existing['close_time'] = datetime.now().isoformat()
                                existing['close_price'] = current
                                existing['pnl_pct'] = RISK_PCT * 100 * RR_MULTIPLIER
                                data['capital'] *= (1 + RISK_PCT * RR_MULTIPLIER)
                                log(f"🟢 {symbol} LONG TARGET HIT")
                                send_telegram(f"🟢 {symbol} TARGET HIT\nP&L: +{RISK_PCT*100*RR_MULTIPLIER}%")
                                save_trades(data)
                                any_open_positions = [t for t in data['trades'] if t.get('status') == 'OPEN']

                # Then check for new signals (if no ANY open position globally)
                if not any_open_positions and signal_info and not open_positions:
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

                    # Update any_open_positions so next symbols in loop know
                    any_open_positions = [t for t in data['trades'] if t.get('status') == 'OPEN']

            # Heartbeat every 15 min
            if (datetime.now() - last_heartbeat).total_seconds() >= 900:
                open_now = [t for t in data['trades'] if t.get('status') == 'OPEN']
                send_telegram(f"💓 Heartbeat\nCapital: ${data['capital']:.2f}\nOpen: {len(open_now)}")
                last_heartbeat = datetime.now()

            time.sleep(CHECK_INTERVAL)

        except Exception as e:
            log(f"ERROR: {e}")
            log(f"TRACEBACK: {traceback.format_exc()}")
            try:
                send_telegram(f"⚠️ Error: {e}")
            except:
                pass
            time.sleep(CHECK_INTERVAL)
            continue

if __name__ == "__main__":
    main()
