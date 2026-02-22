#!/usr/bin/env python3
"""
CRAZY NUMBERS - Polymarket Paper Trading
Triggered by BTC/QQQ/SPY signals from main monitor
Uses: Bayesian + Kelly + Monte Carlo
RR: 2:1
"""

import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json
import os
import requests
import random

# Configuration
SYMBOLS = ['BTC-USD', 'QQQ', 'SPY']
TIMEFRAME = '5m'
CAPITAL = 100  # Separate capital for Polymarket
RISK_PCT = 0.05
ATR_PERIOD = 14
KELLY_FRACTION = 0.25  # Fractional Kelly
MONTE_CARLO_SIMS = 1000
RR = 2  # 2:1 Risk:Reward for Polymarket

# Telegram Config
TELEGRAM_TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
TELEGRAM_CHAT_ID = '5284661901'

DATA_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_poly_trades.json'
LOG_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_poly.log'

# Polymarket API
POLYMARKET_API = "https://clob.polymarket.com/markets"

def log(msg):
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{timestamp}] {msg}"
    print(line)
    with open(LOG_FILE, 'a') as f:
        f.write(line + '\n')

def send_telegram(msg):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        data = {"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "HTML"}
        requests.post(url, data=data, timeout=10)
    except Exception as e:
        log(f"Telegram error: {e}")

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

def detect_swing(df):
    signals = []
    for i in range(10, len(df) - 10):
        current = df.iloc[i]
        left = df.iloc[i-10:i]
        right = df.iloc[i+1:i+11]
        if current['high'] > left['high'].max() and current['high'] > right['high'].max():
            signals.append(('SWING_HIGH', i, float(current['high']), current.name))
        elif current['low'] < left['low'].min() and current['low'] < right['low'].min():
            signals.append(('SWING_LOW', i, float(current['low']), current.name))
    return signals

def bayesian_prob(prior, likelihood_true, likelihood_false):
    """Calculate posterior probability using Bayes theorem"""
    # P(H|E) = P(E|H) * P(H) / P(E)
    # prior = P(H), likelihood_true = P(E|H), likelihood_false = P(E|~H)
    p_evidence = likelihood_true * prior + likelihood_false * (1 - prior)
    posterior = (likelihood_true * prior) / p_evidence if p_evidence > 0 else prior
    return posterior

def kelly_fraction(win_rate, reward_ratio):
    """Calculate Kelly Criterion"""
    # Kelly % = (bp - q) / b
    # b = reward ratio, p = win_rate, q = 1 - win_rate
    p = win_rate
    q = 1 - p
    b = reward_ratio
    kelly = (b * p - q) / b
    return max(0, kelly * KELLY_FRACTION)  # Use fractional Kelly

def monte_carlo(win_rate, trades=100):
    """Run Monte Carlo simulation"""
    results = []
    for _ in range(MONTE_CARLO_SIMS):
        wins = sum(1 for _ in range(trades) if random.random() < win_rate)
        results.append(wins / trades)
    return {
        'mean': np.mean(results),
        'median': np.median(results),
        'prob_above_50': sum(1 for r in results if r > 0.5) / MONTE_CARLO_SIMS,
        'prob_above_60': sum(1 for r in results if r > 0.6) / MONTE_CARLO_SIMS,
        'prob_above_70': sum(1 for r in results if r > 0.7) / MONTE_CARLO_SIMS
    }

def get_live_up_down_markets():
    """Get live 'Up or Down' markets from Polymarket - polls for 5min intervals"""
    try:
        # Try CLOB API for active markets first
        url = "https://clob.polymarket.com/markets?active=true"
        resp = requests.get(url, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            if 'data' in data:
                markets = data['data']
                up_down_markets = []
                for m in markets:
                    q = m.get('question', '').lower()
                    if 'up or down' in q or 'up/down' in q:
                        # Get token price
                        clob = m.get('clobTokenIds')
                        if clob:
                            token_id = clob[0] if isinstance(clob, list) else clob
                            price_url = f"https://clob.polymarket.com/price?tokenId={token_id}"
                            price_resp = requests.get(price_url, timeout=10)
                            if price_resp.status_code == 200:
                                price_data = price_resp.json()
                                yes_price = float(price_data.get('price', 0.5))
                                up_down_markets.append({
                                    'name': m.get('question'),
                                    'yes_price': yes_price,
                                    'no_price': 1 - yes_price,
                                    'volume': m.get('volume'),
                                    'end_date': m.get('endDate'),
                                    'token_id': token_id
                                })
                return up_down_markets
    except Exception as e:
        log(f"Live markets error: {e}")
    return []

def get_polymarket_binary(symbol):
    """Get relevant Polymarket binary for symbol using Gamma API"""
    # First, try to get live "Up or Down" markets
    live_markets = get_live_up_down_markets()
    if live_markets:
        # Find matching live market
        for m in live_markets:
            name = m.get('name', '').lower()
            if 'bitcoin' in name or 'btc' in name:
                log(f"Found live BTC Up/Down: {m['name']}")
                return m

    # Map symbols to Polymarket search keywords
    keywords = {
        'BTC-USD': ['bitcoin', 'btc', 'crypto', 'will bitcoin'],
        'QQQ': ['nasdaq', 'tech', 'will nasdaq', 'qqq'],
        'SPY': ['s&p', 'sp500', 'will sp', 'market']
    }

    try:
        # Search for markets
        search_terms = keywords.get(symbol, [symbol.lower()])
        all_markets = []

        for term in search_terms:
            url = f"https://gamma-api.polymarket.com/markets?search={term}&closed=false"
            resp = requests.get(url, timeout=10)
            if resp.status_code == 200:
                markets = resp.json()
                all_markets.extend(markets)

        if all_markets:
            # Find best matching market (active, has volume)
            for m in all_markets:
                if m.get('volume') and float(m.get('volume', 0)) > 1000:
                    # Get current price
                    clob = m.get('clobTokenIds')
                    if clob:
                        token_id = clob[0] if isinstance(clob, list) else clob
                        price_url = f"https://clob.polymarket.com/price?tokenId={token_id}"
                        price_resp = requests.get(price_url, timeout=10)
                        if price_resp.status_code == 200:
                            price_data = price_resp.json()
                            yes_price = float(price_data.get('price', 0.5))
                            return {
                                'name': m.get('question', 'Unknown'),
                                'yes_price': yes_price,
                                'no_price': 1 - yes_price,
                                'volume': m.get('volume'),
                                'end_date': m.get('endDate')
                            }

        # Fallback - try generic search
        url = "https://gamma-api.polymarket.com/markets?closed=false&limit=50"
        resp = requests.get(url, timeout=10)
        if resp.status_code == 200:
            markets = resp.json()
            for m in markets:
                question = m.get('question', '').lower()
                vol = float(m.get('volume', 0))
                if vol > 50000:  # High volume
                    clob = m.get('clobTokenIds')
                    if clob:
                        token_id = clob[0] if isinstance(clob, list) else clob
                        price_url = f"https://clob.polymarket.com/price?tokenId={token_id}"
                        price_resp = requests.get(price_url, timeout=10)
                        if price_resp.status_code == 200:
                            price_data = price_resp.json()
                            yes_price = float(price_data.get('price', 0.5))
                            return {
                                'name': m.get('question', 'Unknown'),
                                'yes_price': yes_price,
                                'no_price': 1 - yes_price,
                                'volume': m.get('volume'),
                                'end_date': m.get('endDate')
                            }

    except Exception as e:
        log(f"Polymarket API error: {e}")

    return None

def load_trades():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r') as f:
            return json.load(f)
    return {'trades': [], 'capital': CAPITAL, 'start_time': datetime.now().isoformat()}

def save_trades(data):
    with open(DATA_FILE, 'w') as f:
        json.dump(data, f, indent=2, default=str)

def check_signal(symbol):
    """Check for swing signal on symbol"""
    try:
        df = yf.download(symbol, period='3d', interval=TIMEFRAME, progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df.columns = [c.lower() for c in df.columns]

        if len(df) < 30:
            return None, "Insufficient data"

        df['atr'] = get_atr(df, ATR_PERIOD)
        signals = detect_swing(df)

        if not signals:
            return None, "No signals"

        latest = df.iloc[-1]
        last_sig = signals[-1]
        sig_type, idx, sig_price, timestamp = last_sig

        # Return latest signal
        return {
            'symbol': symbol,
            'type': sig_type,
            'price': sig_price,
            'timestamp': str(timestamp),
            'current_price': latest['close'],
            'atr': latest['atr']
        }, None

    except Exception as e:
        return None, str(e)

def main():
    log("=" * 60)
    log("CRAZY NUMBERS - POLYMARKET PAPER TRADING")
    log(f"Symbols: {SYMBOLS}")
    log(f"Risk: {RISK_PCT*100}% | RR: {RR}:1")
    log("Bayesian + Kelly + Monte Carlo")
    log("=" * 60)

    data = load_trades()
    last_signals = {}

    while True:
        log("-" * 40)
        log(f"Checking for signals...")

        for symbol in SYMBOLS:
            signal_info, error = check_signal(symbol)

            if signal_info:
                sig_key = f"{signal_info['symbol']}_{signal_info['type']}_{signal_info['price']}"

                if sig_key not in last_signals:
                    # New signal - calculate Polymarket trade
                    log(f"*** NEW SIGNAL: {symbol} ***")

                    # Get Polymarket binary
                    binary = get_polymarket_binary(symbol)
                    if not binary:
                        # No crypto binary - use 50% as base probability
                        log(f"  No matching binary found - using 50% base")
                        current_price = 0.50
                        implied_prob = current_price
                        binary_name = "No matching binary"
                    else:
                        current_price = binary['yes_price']
                        implied_prob = current_price
                        log(f"  Binary: {binary['name']}")
                        log(f"  Current Price: ${current_price:.4f} ({implied_prob:.1%})")
                        binary_name = binary['name']

                    # Bayesian calculation
                    # Prior = implied probability from market
                    # Likelihood based on our signal
                    prior = implied_prob
                    likelihood = 0.7 if signal_info['type'] == 'SWING_LOW' else 0.3
                    true_prob = bayesian_prob(prior, likelihood, 1 - likelihood)

                    log(f"  Market Implied: {implied_prob:.1%}")
                    log(f"  Bayesian True: {true_prob:.1%}")

                    # Monte Carlo
                    mc_results = monte_carlo(true_prob)
                    log(f"  Monte Carlo >50%: {mc_results['prob_above_50']:.1%}")
                    log(f"  Monte Carlo >60%: {mc_results['prob_above_60']:.1%}")

                    # Kelly position sizing
                    kelly_pct = kelly_fraction(true_prob, RR)
                    log(f"  Kelly Size: {kelly_pct:.1%}")

                    # Decide: YES or NO based on signal + probability
                    if signal_info['type'] == 'SWING_LOW' and true_prob > 0.5:
                        direction = 'YES'
                        entry = current_price
                        stop = current_price * 0.9  # 10% stop
                        target = current_price * 1.2  # 20% target (2:1)
                        win_rate = true_prob
                    elif signal_info['type'] == 'SWING_HIGH' and true_prob < 0.5:
                        direction = 'NO'  # Short the binary
                        entry = current_price
                        stop = current_price * 1.1
                        target = current_price * 0.8
                        win_rate = 1 - true_prob
                    else:
                        log(f"  Skipping: No clear edge")
                        continue

                    # Only trade if Monte Carlo confirms >50% win rate
                    if mc_results['prob_above_50'] < 0.5:
                        log(f"  Skipping: Monte Carlo < 50%")
                        continue

                    # Only trade if binary price is cheap (< 0.30) - higher upside
                    if current_price >= 0.30:
                        log(f"  Skipping: Binary price ${current_price:.2f} >= $0.30 (need cheaper)")
                        continue

                    current_capital = data['capital']
                    risk_amount = current_capital * RISK_PCT
                    position_size = risk_amount / abs(entry - target)

                    log(f"  Action: {direction}")
                    log(f"  Entry: ${entry:.4f}")
                    log(f"  Stop: ${stop:.4f}")
                    log(f"  Target: ${target:.4f}")
                    log(f"  Capital: ${current_capital:.2f}")

                    # Record trade
                    trade = {
                        'time': datetime.now().isoformat(),
                        'symbol': symbol,
                        'binary_name': binary_name,
                        'direction': direction,
                        'entry': entry,
                        'stop': stop,
                        'target': target,
                        'position_size': position_size,
                        'implied_prob': implied_prob,
                        'bayesian_prob': true_prob,
                        'kelly_pct': kelly_pct,
                        'mc_prob_above_50': mc_results['prob_above_50'],
                        'status': 'OPEN'
                    }
                    data['trades'].append(trade)
                    save_trades(data)

                    # Telegram
                    tg_msg = f"🎯 <b>CRAZY NUMBERS POLYMARKET</b>\n\n"
                    tg_msg += f"{symbol} → {binary_name}\n"
                    tg_msg += f"{direction} @ ${entry:.4f}\n"
                    tg_msg += f"Target: ${target:.4f}\n"
                    tg_msg += f"Bayesian: {true_prob:.1%} | MC: {mc_results['prob_above_50']:.1%}\n"
                    tg_msg += f"💰 Capital: ${current_capital:.2f}"
                    send_telegram(tg_msg)

                    last_signals[sig_key] = trade

                else:
                    # Check existing trade
                    existing = last_signals[sig_key]
                    if existing['status'] == 'OPEN':
                        # Check if closed (simplified - in real would poll price)
                        pass

        log("Sleeping 5 minutes (waiting for Crazy Numbers signal)...")
        import time
        time.sleep(300)

if __name__ == "__main__":
    main()
