#!/usr/bin/env python3
"""
CLAWBOT Status Report Generator
Uses VectorBT and QuantStats format
Run on demand: python3 clawbot_report.py
"""

import ccxt
import pandas as pd
import numpy as np
import json
import random
import os
from datetime import datetime, timedelta
import quantstats as qs

# Config
DATA_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_paper_trades.json'
TELEGRAM_TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
TELEGRAM_CHAT_ID = '5284661901'

def load_trades():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r') as f:
            return json.load(f)
    return {'trades': [], 'capital': 100}

def calc_max_consecutive(trades):
    """Calculate max consecutive wins/losses"""
    if not trades:
        return 0, 0

    wins = []
    losses = []
    current_wins = 0
    current_losses = 0

    for t in trades:
        status = t.get('status')
        if status == 'TAKE_PROFIT':
            current_wins += 1
            current_losses = 0
            wins.append(current_wins)
        elif status == 'STOPPED':
            current_losses += 1
            current_wins = 0
            losses.append(current_losses)

    return max(wins) if wins else 0, max(losses) if losses else 0

def calc_drawdown(trades, initial_capital=100):
    """Calculate maximum drawdown"""
    equity = initial_capital
    peak = equity
    max_dd = 0
    equity_curve = [equity]

    for t in trades:
        if t.get('status') == 'TAKE_PROFIT':
            equity *= (1 + t.get('pnl_pct', 0) / 100)
        elif t.get('status') == 'STOPPED':
            equity *= (1 + t.get('pnl_pct', 0) / 100)
        equity_curve.append(equity)
        peak = max(peak, equity)
        dd = (peak - equity) / peak * 100
        max_dd = max(max_dd, dd)

    return max_dd, equity_curve

def calc_sharpe(trades, risk_free_rate=0.05):
    """Calculate Sharpe ratio approximation"""
    if not trades or len(trades) < 2:
        return 0

    returns = []
    for t in trades:
        if t.get('status') in ['TAKE_PROFIT', 'STOPPED']:
            returns.append(t.get('pnl_pct', 0) / 100)

    if not returns:
        return 0

    returns = np.array(returns)
    avg_return = np.mean(returns)
    std_return = np.std(returns)

    if std_return == 0:
        return 0

    sharpe = (avg_return - risk_free_rate/252) / std_return * np.sqrt(252)
    return sharpe

def calc_sortino(trades, risk_free_rate=0.05):
    """Calculate Sortino ratio"""
    if not trades or len(trades) < 2:
        return 0

    returns = []
    for t in trades:
        if t.get('status') in ['TAKE_PROFIT', 'STOPPED']:
            returns.append(t.get('pnl_pct', 0) / 100)

    if not returns:
        return 0

    returns = np.array(returns)
    avg_return = np.mean(returns)
    downside = returns[returns < 0]

    if len(downside) == 0:
        return float('inf')

    downside_std = np.std(downside)
    if downside_std == 0:
        return float('inf')

    sortino = (avg_return - risk_free_rate/252) / downside_std * np.sqrt(252)
    return sortino

def calc_win_loss_ratio(trades):
    """Calculate average win vs average loss"""
    wins = [t['pnl_pct'] for t in trades if t.get('status') == 'TAKE_PROFIT']
    losses = [abs(t['pnl_pct']) for t in trades if t.get('status') == 'STOPPED']

    avg_win = np.mean(wins) if wins else 0
    avg_loss = np.mean(losses) if losses else 0

    return avg_win, avg_loss, avg_win/avg_loss if avg_loss > 0 else 0

def monte_carlo_full(trades, n_sims=50000):
    """Full Monte Carlo simulation"""
    closed = [t for t in trades if t.get('status') in ['TAKE_PROFIT', 'STOPPED']]
    if not closed:
        return {}

    wins = sum(1 for t in closed if t.get('status') == 'TAKE_PROFIT')
    win_rate = wins / len(closed)

    results = []
    for _ in range(n_sims):
        equity = 100
        for _ in range(len(closed)):
            if random.random() < win_rate:
                equity *= 1.45  # 45% win (15% * 3)
            else:
                equity *= 0.85  # 15% loss
        results.append(equity)

    results.sort()
    return {
        'p10': results[int(len(results) * 0.10)],
        'p25': results[int(len(results) * 0.25)],
        'p50': results[int(len(results) * 0.50)],
        'p75': results[int(len(results) * 0.75)],
        'p90': results[int(len(results) * 0.90)],
        'bankruptcy': sum(1 for r in results if r < 1) / n_sims * 100
    }

def generate_report():
    """Generate full QuantStats/VectorBT style report"""
    data = load_trades()
    trades = data.get('trades', [])
    closed = [t for t in trades if t.get('status') in ['TAKE_PROFIT', 'STOPPED']]
    open_trades = [t for t in trades if t.get('status') == 'OPEN']

    # Basic stats
    wins = sum(1 for t in closed if t.get('status') == 'TAKE_PROFIT')
    losses = sum(1 for t in closed if t.get('status') == 'STOPPED')
    total = len(closed)
    win_rate = (wins / total * 100) if total > 0 else 0

    # Capital
    initial_capital = 100
    current_capital = data.get('capital', 100)
    total_return = ((current_capital / initial_capital) - 1) * 100

    # Advanced stats
    max_consec_wins, max_consec_losses = calc_max_consecutive(trades)
    max_dd, equity_curve = calc_drawdown(trades, initial_capital)
    sharpe = calc_sharpe(trades)
    sortino = calc_sortino(trades)
    avg_win, avg_loss, wl_ratio = calc_win_loss_ratio(trades)

    # Monte Carlo
    mc = monte_carlo_full(trades)

    # Get live BTC price
    try:
        kucoin = ccxt.kucoin({'enableRateLimit': True})
        btc = kucoin.fetch_ticker('BTC/USDT')
        btc_price = btc['last']
    except:
        btc_price = 0

    # Build comprehensive message
    msg = f"""📊 <b>CLAWBOT PORTFOLIO REPORT</b>

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💰 <b>CAPITAL</b>
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Started: ${initial_capital}
Current: ${current_capital:,.2f}
Return: {total_return:+,.1f}%

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📈 <b>TRADING STATS</b>
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Total Trades: {total}
Wins: {wins} | Losses: {losses} | Open: {len(open_trades)}
Win Rate: {win_rate:.1f}%
Risk: 15% | RR: 1:3

Avg Win: +{avg_win:.1f}%
Avg Loss: -{avg_loss:.1f}%
Win/Loss Ratio: {wl_ratio:.2f}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🔥 <b>STREAKS</b>
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Max Consecutive Wins: {max_consec_wins}
Max Consecutive Losses: {max_consec_losses}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📉 <b>DRAWDAWN</b>
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Max Drawdown: {max_dd:.1f}%

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚖️ <b>RISK METRICS</b>
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Sharpe Ratio: {sharpe:.2f}
Sortino Ratio: {sortino:.2f}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🎲 <b>MONTE CARLO (50K runs)</b>
━━━━━━━━━━━━━━━━━━━━━━━━━━━━"""

    if mc:
        msg += f"""
10th %: ${mc['p10']:,.0f} ({((mc['p10']/100)-1)*100:+,.0f}%)
25th %: ${mc['p25']:,.0f} ({((mc['p25']/100)-1)*100:+,.0f}%)
50th %: ${mc['p50']:,.0f} ({((mc['p50']/100)-1)*100:+,.0f}%)
75th %: ${mc['p75']:,.0f} ({((mc['p75']/100)-1)*100:+,.0f}%)
90th %: ${mc['p90']:,.0f} ({((mc['p90']/100)-1)*100:+,.0f}%)
Bankruptcy: {mc['bankruptcy']:.1f}%"""

    msg += f"""

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 <b>OPEN POSITIONS</b>
━━━━━━━━━━━━━━━━━━━━━━━━━━━━"""

    if open_trades:
        for t in open_trades:
            msg += f"""
{t['symbol']} {t['direction']}
Entry: ${t['entry']:,.2f}
Stop: ${t['stop']:,.2f} | Target: ${t['target']:,.2f}"""
    else:
        msg += "\nNo open positions"

    if btc_price:
        msg += f"""

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💵 BTC Price: ${btc_price:,.2f}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT Ghost to the Post"""

    return msg

def send_telegram(msg):
    """Send to Telegram"""
    import requests
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    data = {"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "HTML"}
    resp = requests.post(url, data=data, timeout=30)
    return resp.status_code == 200

if __name__ == "__main__":
    msg = generate_report()
    success = send_telegram(msg)
    if success:
        print("✅ Report sent to Telegram!")
    else:
        print("❌ Failed to send")
        print(msg)
