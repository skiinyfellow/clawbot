#!/usr/bin/env python3
"""
CRAZY NUMBERS Paper Trading Monitor
Strategy: Ghost to the Post (Swing High=SHORT, Swing Low=LONG)
Monitors: BTC-USD, QQQ (NASDAQ), SPY (S&P 500)
Running in background - will report in 5 hours
"""

import ccxt
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json
import os
import requests
import random

# Real-time exchanges (CCXT)
kucoin = None
gate = None

try:
    kucoin = ccxt.kucoin({'enableRateLimit': True})
except:
    pass

try:
    gate = ccxt.gate({'enableRateLimit': True})
except:
    pass

def fetch_realtime_ohlcv(symbol, timeframe='5m', limit=200):
    """Fetch real-time OHLCV from available exchanges"""
    # Map symbols to exchanges
    crypto_symbols = {
        'BTC-USD': ('BTC/USDT', kucoin),
        'ETH-USD': ('ETH/USDT', kucoin),
        'SOL': ('SOL/USDT', gate),
        'XRP': ('XRP/USDT', gate),
    }
    stock_symbols = {
        'QQQ': ('QQQX/USDT', gate),  # Gate.io synthetic QQQ
        'TSLA': ('TSLAON/USDT', gate), # Gate.io synthetic TSLA
    }

    # Check if it's a crypto pair
    if symbol in crypto_symbols:
        sym, exchange = crypto_symbols[symbol]
    elif symbol in stock_symbols:
        sym, exchange = stock_symbols[symbol]
    else:
        # Try direct mapping
        sym = symbol if '/' in symbol else f"{symbol}/USDT"
        exchange = kucoin

    try:
        if exchange:
            ohlcv = exchange.fetch_ohlcv(sym, timeframe, limit=limit)
            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            return df
    except Exception as e:
        log(f"Realtime fetch error for {symbol}: {e}")

    return None

# Configuration
SYMBOLS = ['BTC-USD', 'QQQ', 'TSLA', 'SOL', 'ETH', 'XRP']  # 6 markets
TIMEFRAME = '5m'
CAPITAL = 100
RISK_PCT = 0.01        # 1% risk per trade
RR_MULTIPLIER = 3      # 1:3 Risk:Reward (target = 3 ATR)
ATR_PERIOD = 14
CHECK_INTERVAL = 15     # Check every 15 seconds
SLIPPAGE_BUFFER = 0.001  # 0.1% slippage buffer

# Exchange Settings (for realistic PnL)
EXCHANGE = 'gate'  # 'kucoin' or 'gate' (use gate for stocks)
FEE_PCT = 0.002      # Gate: 0.2%
SPREAD_PCT = 0.0003   # Average spread

REPORT_MINUTES = 999999  # Disabled - only send on request

# Telegram Config
TELEGRAM_TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
TELEGRAM_CHAT_ID = '5284661901'

DATA_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_paper_trades.json'
LOG_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_monitor.log'

def send_telegram(msg):
    """Send message to Telegram"""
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
    return {'trades': [], 'capital': CAPITAL, 'start_time': datetime.now().isoformat()}

def save_trades(data):
    with open(DATA_FILE, 'w') as f:
        json.dump(data, f, indent=2, default=str)

# ===== POLYMARKET FUNCTIONS (triggered on signal) =====

POLY_DATA_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_poly_trades.json'
POLY_RR = 2  # 2:1 Risk:Reward for Polymarket

def bayesian_prob(prior, likelihood_true, likelihood_false):
    p_evidence = likelihood_true * prior + likelihood_false * (1 - prior)
    posterior = (likelihood_true * prior) / p_evidence if p_evidence > 0 else prior
    return posterior

def monte_carlo(win_rate, trades=100):
    results = []
    for _ in range(1000):
        wins = sum(1 for _ in range(trades) if random.random() < win_rate)
        results.append(wins / trades)
    return {
        'prob_above_50': sum(1 for r in results if r > 0.5) / 1000,
        'prob_above_60': sum(1 for r in results if r > 0.6) / 1000
    }

def get_live_up_down_markets():
    """Get live 'Up or Down' markets from Polymarket"""
    try:
        url = "https://clob.polymarket.com/markets?active=true"
        resp = requests.get(url, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            if 'data' in data:
                for m in data['data']:
                    q = m.get('question', '').lower()
                    if 'up or down' in q or 'up/down' in q:
                        clob = m.get('clobTokenIds')
                        if clob:
                            token_id = clob[0] if isinstance(clob, list) else clob
                            price_url = f"https://clob.polymarket.com/price?tokenId={token_id}"
                            price_resp = requests.get(price_url, timeout=10)
                            if price_resp.status_code == 200:
                                price_data = price_resp.json()
                                yes_price = float(price_data.get('price', 0.5))
                                return {
                                    'name': m.get('question'),
                                    'yes_price': yes_price,
                                    'no_price': 1 - yes_price,
                                    'volume': m.get('volume'),
                                    'token_id': token_id
                                }
    except Exception as e:
        log(f"Live markets error: {e}")
    return None

def check_polymarket(signal_info):
    """Check Polymarket when Crazy Numbers triggers a signal"""
    symbol = signal_info['symbol']
    log(f"  Checking Polymarket for {symbol}...")

    # Try live Up/Down markets first
    binary = get_live_up_down_markets()
    if binary:
        name = binary.get('name', '').lower()
        if 'bitcoin' in name or 'btc' in name:
            log(f"  Found live BTC Up/Down: {binary['name']}")
            current_price = binary['yes_price']
        else:
            binary = None

    if not binary:
        log(f"  No matching binary found")
        return None

    # Check price filter (< 0.30)
    if current_price >= 0.30:
        log(f"  Skipping: Binary price ${current_price:.2f} >= $0.30")
        return None

    # Bayesian calculation
    implied_prob = current_price
    likelihood = 0.7 if signal_info['type'] == 'SWING_LOW' else 0.3
    true_prob = bayesian_prob(implied_prob, likelihood, 1 - likelihood)

    log(f"  Binary: {binary['name']}")
    log(f"  Price: ${current_price:.4f} ({implied_prob:.1%})")
    log(f"  Bayesian True: {true_prob:.1%}")

    # Monte Carlo
    mc = monte_carlo(true_prob)
    log(f"  Monte Carlo >50%: {mc['prob_above_50']:.1%}")

    # Check filters
    if mc['prob_above_50'] < 0.5:
        log(f"  Skipping: Monte Carlo < 50%")
        return None

    # Determine direction
    if signal_info['type'] == 'SWING_LOW' and true_prob > 0.5:
        direction = 'YES'
        entry = current_price
        stop = current_price * 0.9
        target = current_price * 1.2
    elif signal_info['type'] == 'SWING_HIGH' and true_prob < 0.5:
        direction = 'NO'
        entry = current_price
        stop = current_price * 1.1
        target = current_price * 0.8
    else:
        log(f"  Skipping: No clear edge")
        return None

    # Record poly trade
    poly_data = {'trades': [], 'capital': 100, 'start_time': datetime.now().isoformat()}
    if os.path.exists(POLY_DATA_FILE):
        with open(POLY_DATA_FILE, 'r') as f:
            poly_data = json.load(f)

    trade = {
        'time': datetime.now().isoformat(),
        'symbol': symbol,
        'binary_name': binary['name'],
        'direction': direction,
        'entry': entry,
        'stop': stop,
        'target': target,
        'bayesian_prob': true_prob,
        'mc_prob': mc['prob_above_50'],
        'status': 'OPEN'
    }
    poly_data['trades'].append(trade)
    with open(POLY_DATA_FILE, 'w') as f:
        json.dump(poly_data, f, indent=2, default=str)

    # Send Telegram
    tg_msg = f"🎯 <b>CRAZY NUMBERS POLYMARKET</b>\n\n"
    tg_msg += f"{symbol} → {binary['name']}\n"
    tg_msg += f"{direction} @ ${entry:.4f}\n"
    tg_msg += f"Target: ${target:.4f}\n"
    tg_msg += f"Bayesian: {true_prob:.1%} | MC: {mc['prob_above_50']:.1%}\n"
    tg_msg += f"💰 Poly Capital: ${poly_data['capital']:.2f}"
    send_telegram(tg_msg)

    log(f"  POLY TRADE: {direction} @ ${entry:.4f}")
    return trade

# ===== END POLYMARKET FUNCTIONS =====

def check_symbol(symbol):
    """Check for new swing signals on a symbol using real-time data"""
    try:
        # Use real-time exchanges (no yfinance)
        df = fetch_realtime_ohlcv(symbol, '5m', limit=200)

        if df is None or len(df) < 30:
            return None, "No real-time data available"

        df['atr'] = get_atr(df, ATR_PERIOD)
        signals = detect_swing_high_low(df)

        if not signals:
            return None, "No signals"

        latest = df.iloc[-1]
        last_sig = signals[-1]
        sig_type, idx, sig_price, timestamp = last_sig

        # Return the latest signal (no age filter - catch ALL signals like backtest)
        # This ensures we get maximum trades like the backtest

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

def main():
    log("=" * 60)
    log("CRAZY NUMBERS PAPER TRADING MONITOR STARTED")
    log(f"Symbols: {SYMBOLS}")
    log(f"Timeframe: {TIMEFRAME}")
    log(f"Capital: ${CAPITAL}")
    log(f"Risk per trade: {RISK_PCT*100}%")
    log(f"Report in: {REPORT_MINUTES} minutes")
    log("=" * 60)

    data = load_trades()
    start_time = datetime.now()
    last_report_time = datetime.now()
    last_heartbeat = datetime.now()
    last_signals = {}  # Track which signals we've already reported

    # Check for open positions on startup
    open_on_startup = [t for t in data['trades'] if t.get('status') == 'OPEN']
    waiting_for_close = len(open_on_startup) > 0  # Flag: don't open new trades until position closes
    if open_on_startup:
        log(f"Found {len(open_on_startup)} open position(s) on startup - will monitor only")
        send_telegram(f"🔄 CLAWBOT RECONNECTED\n\nFound {len(open_on_startup)} open position(s)\nWill monitor until closed, then resume trading.")

    while True:  # Run indefinitely
        log("-" * 40)
        log(f"Checking... {datetime.now().strftime('%H:%M:%S')}")

        for symbol in SYMBOLS:
            signal_info, error = check_symbol(symbol)

            # FIRST: Check if any open position should be closed
            open_positions = [t for t in data['trades'] if t.get('status') == 'OPEN' and t.get('symbol') == symbol]
            has_open_position = len(open_positions) > 0

            if has_open_position and signal_info:
                # Check if the open position hit stop or target
                existing = open_positions[0]
                current = signal_info['current_price']

                if existing['status'] == 'OPEN':
                    if existing['direction'] == 'SHORT':
                        if current >= existing['stop']:
                            existing['status'] = 'STOPPED'
                            existing['close_time'] = datetime.now().isoformat()
                            exit_price = current * (1 + SPREAD_PCT + FEE_PCT + SLIPPAGE_BUFFER)
                            existing['close_price'] = exit_price
                            existing['pnl_pct'] = -RISK_PCT * 100
                            data['capital'] = data['capital'] * (1 - RISK_PCT)
                            log(f"  {symbol} SHORT STOPPED at ${exit_price:.2f}")
                            send_telegram(f"🔴 {symbol} SHORT STOPPED\nPrice: ${exit_price:.2f}\nP&L: -{RISK_PCT * 100}%\n💰 New Balance: ${data['capital']:.2f}")
                            save_trades(data)
                            has_open_position = False
                            waiting_for_close = False  # Position closed
                            waiting_for_close = False  # Resume trading
                        elif current <= existing['target']:
                            existing['status'] = 'TAKE_PROFIT'
                            existing['close_time'] = datetime.now().isoformat()
                            exit_price = current * (1 - SPREAD_PCT - FEE_PCT - SLIPPAGE_BUFFER)
                            existing['close_price'] = exit_price
                            existing['pnl_pct'] = RISK_PCT * 100 * RR_MULTIPLIER
                            data['capital'] = data['capital'] * (1 + RISK_PCT * RR_MULTIPLIER)
                            log(f"  {symbol} SHORT TARGET HIT at ${exit_price:.2f}")
                            send_telegram(f"🟢 {symbol} SHORT TARGET HIT\nPrice: ${exit_price:.2f}\nP&L: +{RISK_PCT * 100 * RR_MULTIPLIER}%\n💰 New Balance: ${data['capital']:.2f}")
                            save_trades(data)
                            has_open_position = False
                            waiting_for_close = False
                    else:  # LONG
                        if current <= existing['stop']:
                            existing['status'] = 'STOPPED'
                            existing['close_time'] = datetime.now().isoformat()
                            exit_price = current * (1 - SPREAD_PCT - FEE_PCT - SLIPPAGE_BUFFER)
                            existing['close_price'] = exit_price
                            existing['pnl_pct'] = -RISK_PCT * 100
                            data['capital'] = data['capital'] * (1 - RISK_PCT)
                            log(f"  {symbol} LONG STOPPED at ${exit_price:.2f}")
                            send_telegram(f"🔴 {symbol} LONG STOPPED\nPrice: ${exit_price:.2f}\nP&L: -{RISK_PCT * 100}%\n💰 New Balance: ${data['capital']:.2f}")
                            save_trades(data)
                            has_open_position = False
                            waiting_for_close = False
                        elif current >= existing['target']:
                            existing['status'] = 'TAKE_PROFIT'
                            existing['close_time'] = datetime.now().isoformat()
                            exit_price = current * (1 + SPREAD_PCT + FEE_PCT + SLIPPAGE_BUFFER)
                            existing['close_price'] = exit_price
                            existing['pnl_pct'] = RISK_PCT * 100 * RR_MULTIPLIER
                            data['capital'] = data['capital'] * (1 + RISK_PCT * RR_MULTIPLIER)
                            log(f"  {symbol} LONG TARGET HIT at ${exit_price:.2f}")
                            send_telegram(f"🟢 {symbol} LONG TARGET HIT\nPrice: ${exit_price:.2f}\nP&L: +{RISK_PCT * 100 * RR_MULTIPLIER}%\n💰 New Balance: ${data['capital']:.2f}")
                            save_trades(data)
                            has_open_position = False
                            waiting_for_close = False

            # SECOND: Check for new signals (only if no open position)
            if signal_info and not has_open_position and not waiting_for_close:
                log(f"*** NEW SIGNAL: {symbol} ***")
                log(f"  Type: {signal_info['type']}")
                log(f"  Signal Price: ${signal_info['price']:.2f}")
                log(f"  Current Price: ${signal_info['current_price']:.2f}")
                log(f"  ATR: ${signal_info['atr']:.2f}")

                if signal_info['type'] == 'SWING_HIGH':
                    direction = 'SHORT'
                    # Entry includes spread + fee (buy at ask, but we're shorting so we sell into market)
                    entry = signal_info['current_price'] * (1 + SPREAD_PCT + FEE_PCT)
                    # Add slippage buffer: stop slightly further, target slightly closer
                    stop = entry + signal_info['atr'] * (1 + SLIPPAGE_BUFFER)
                    target = entry - (signal_info['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE_BUFFER)
                else:
                    direction = 'LONG'
                    # Entry includes spread + fee (buy at ask)
                    entry = signal_info['current_price'] * (1 + SPREAD_PCT + FEE_PCT)
                    stop = entry - signal_info['atr'] * (1 + SLIPPAGE_BUFFER)
                    target = entry + (signal_info['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE_BUFFER)

                    current_capital = data['capital']
                    risk_amount = current_capital * RISK_PCT
                    position_size = risk_amount / abs(entry - stop)

                    log(f"  Action: {direction}")
                    log(f"  Entry: ${entry:.2f}")
                    log(f"  Stop: ${stop:.2f}")
                    log(f"  Target: ${target:.2f}")
                    log(f"  Position: {position_size:.4f}")
                    log(f"  Capital: ${current_capital:.2f}")
                    log(f"  Risk: {RISK_PCT*100:.0f}%")

                    # Send Telegram notification
                    risk_msg = f"{RISK_PCT*100:.0f}%"
                    tg_msg = f"🟢 <b>CRAZY NUMBERS SIGNAL</b>\n\n{symbol} {direction}\nEntry: ${entry:.2f}\nStop: ${stop:.2f}\nTarget: ${target:.2f}\nRisk: {risk_msg} (${risk_amount:.2f})\n💰 Capital: ${current_capital:.2f}"
                    send_telegram(tg_msg)

                    # Record trade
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

                    # Check Polymarket when Crazy Numbers signal triggers
                    check_polymarket(signal_info)

                    last_signals[sig_key] = trade
            elif signal_info:
                # Already have signal, just track it
                last_signals[sig_key] = signal_info
            else:
                if error and error != "No signals":
                    log(f"{symbol}: Error - {error}")

        # Check if report is due (disabled by default)
        if REPORT_MINUTES < 100000 and (datetime.now() - last_report_time).total_seconds() >= REPORT_MINUTES * 60:
            # Send hourly status report
            trades = data.get('trades', [])
            wins = sum(1 for t in trades if t.get('status') == 'TAKE_PROFIT')
            losses = sum(1 for t in trades if t.get('status') == 'STOPPED')
            open_trades = [t for t in trades if t.get('status') == 'OPEN']
            closed = wins + losses

            # Get current prices for unrealized PnL
            try:
                import ccxt
                kucoin = ccxt.kucoin({'enableRateLimit': True})
                gate = ccxt.gate({'enableRateLimit': True})
                btc = kucoin.fetch_ticker('BTC/USDT')
                btc_price = btc['last']
                qqq = gate.fetch_ticker('QQQX/USDT')
                qqq_price = qqq['last']
                spy = gate.fetch_ticker('SPYON/USDT')
                spy_price = spy['last']
            except:
                btc_price = qqq_price = spy_price = 0

            prices = {'BTC-USD': btc_price, 'QQQ': qqq_price, 'SPY': spy_price}

            hourly_msg = f"📊 CLAWBOT STATUS REPORT\n"
            hourly_msg += f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            hourly_msg += f"CAPITAL: ${data['capital']:.2f}\n"
            hourly_msg += f"Started: $100.00\n"
            pnl = data['capital'] - 100
            hourly_msg += f"PnL: +${pnl:.2f} ({pnl/100*100:.1f}%)\n"
            hourly_msg += f"\n"
            hourly_msg += f"PRICES (Real-time):\n"
            hourly_msg += f"  BTC: ${btc_price:,.2f}\n"
            hourly_msg += f"  QQQ: ${qqq_price:.2f}\n"
            hourly_msg += f"  SPY: ${spy_price:.2f}\n"
            hourly_msg += f"\n"
            hourly_msg += f"TRADES: {len(trades)} total\n"
            hourly_msg += f"  Wins: {wins} | Losses: {losses} | Open: {len(open_trades)}\n"
            if closed > 0:
                hourly_msg += f"  Win Rate: {wins/closed*100:.1f}%\n"
            hourly_msg += f"\n"
            if open_trades:
                hourly_msg += f"OPEN POSITIONS:\n"
                for t in open_trades:
                    current = prices.get(t['symbol'], t['entry'])
                    entry = t['entry']
                    direction = t['direction']
                    if direction == 'LONG':
                        pnl_pct = (current - entry) / entry * 100
                    else:
                        pnl_pct = (entry - current) / entry * 100
                    hourly_msg += f"  {t['symbol']} {direction} @ ${entry:.2f}\n"
                    hourly_msg += f"    Current: ${current:.2f} | PnL: {pnl_pct:+.2f}%\n"
                    hourly_msg += f"    Stop: ${t['stop']:.2f} | Target: ${t['target']:.2f}\n"
            hourly_msg += f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
            send_telegram(hourly_msg)
            last_report_time = datetime.now()

        # Sleep until next check
        log(f"Next check in {CHECK_INTERVAL // 60} minutes...")
        import time
        time.sleep(CHECK_INTERVAL)

        # Heartbeat - send every 30 minutes if no activity
        if (datetime.now() - last_heartbeat).total_seconds() >= 1800:
            open_now = [t for t in data['trades'] if t.get('status') == 'OPEN']
            status_msg = f"💓 CLAWBOT HEARTBEAT\n\nRunning: OK\nOpen Positions: {len(open_now)}\nCapital: ${data['capital']:.2f}"
            send_telegram(status_msg)
            last_heartbeat = datetime.now()

    # This won't be reached (infinite loop)
    # Generate final report
    log("=" * 60)
    log("FINAL REPORT")
    log("=" * 60)

    trades = data.get('trades', [])
    open_trades = [t for t in trades if t.get('status') == 'OPEN']
    closed_trades = [t for t in trades if t.get('status') in ['STOPPED', 'TAKE_PROFIT']]

    wins = len([t for t in closed_trades if t.get('status') == 'TAKE_PROFIT'])
    losses = len([t for t in closed_trades if t.get('status') == 'STOPPED'])

    total_pnl = sum([t.get('pnl_pct', 0) for t in closed_trades])

    log(f"Total Signals: {len(trades)}")
    log(f"Open Trades: {len(open_trades)}")
    log(f"Closed Trades: {len(closed_trades)}")
    log(f"Wins: {wins}")
    log(f"Losses: {losses}")
    if closed_trades:
        log(f"Win Rate: {wins/len(closed_trades)*100:.1f}%")
    log(f"Final Capital (compounded): ${data['capital']:.2f}")

    # Send final report to Telegram
    final_msg = f"📊 <b>CRAZY NUMBERS 5-HOUR REPORT</b>\n\n"
    final_msg += f"Signals: {len(trades)} | Closed: {len(closed_trades)}\n"
    final_msg += f"Wins: {wins} | Losses: {losses}\n"
    if closed_trades:
        final_msg += f"Win Rate: {wins/len(closed_trades)*100:.1f}%\n"
    final_msg += f"💰 Final Capital: ${data['capital']:.2f}"
    send_telegram(final_msg)

    if trades:
        log("\nTRADE LOG:")
        for t in trades:
            log(f"  {t['time'][:19]} | {t['symbol']} | {t['direction']} | {t.get('status', 'OPEN')}")

    # Save final report
    report = {
        'generated_at': datetime.now().isoformat(),
        'duration_minutes': REPORT_MINUTES,
        'symbols': SYMBOLS,
        'timeframe': TIMEFRAME,
        'starting_capital': CAPITAL,
        'total_signals': len(trades),
        'open_trades': len(open_trades),
        'closed_trades': len(closed_trades),
        'wins': wins,
        'losses': losses,
        'win_rate': wins/len(closed_trades)*100 if closed_trades else 0,
        'total_pnl_pct': total_pnl,
        'final_capital': CAPITAL * (1 + total_pnl/100),
        'trades': trades
    }

    report_file = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_5hr_report.json'
    with open(report_file, 'w') as f:
        json.dump(report, f, indent=2, default=str)

    log(f"\nReport saved to: {report_file}")
    log("MONITORING COMPLETE")

if __name__ == "__main__":
    main()
