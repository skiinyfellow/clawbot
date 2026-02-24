#!/usr/bin/env python3
"""
CLAWBOT MT5-Style Report Generator
Generates detailed reports for both Polymarket and regular trading bots
"""

import json
import math
import os
import sys
import requests
from datetime import datetime, timedelta
from pathlib import Path

# Load .env from correct location
env_path = Path(__file__).parent / '.env'
if env_path.exists():
    with open(env_path) as f:
        for line in f:
            if '=' in line and not line.startswith('#'):
                key, val = line.strip().split('=', 1)
                os.environ.setdefault(key, val)

# Config
TELEGRAM_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID')

POLY_TRADES = "tmp/clawbot_poly_trades.json"
MONITOR_TRADES = "tmp/clawbot_paper_trades.json"

def load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except:
        return {"trades": [], "capital": 100}

def send_telegram(msg):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print(f"[TG] {msg[:80]}...")
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, json={'chat_id': TELEGRAM_CHAT_ID, 'text': msg}, timeout=10)
        print(f"[TG] Sent")
    except Exception as e:
        print(f"[TG] Error: {e}")

def calculate_metrics(trades, initial_capital=100):
    """Calculate comprehensive trading metrics"""
    if not trades:
        return {}

    # Filter closed trades for PnL
    closed = [t for t in trades if t.get('status') in ['CLOSED', 'TAKE_PROFIT', 'STOPPED', 'WON', 'LOSS']]
    open_trades = [t for t in trades if t.get('status') == 'OPEN']

    if not closed and not open_trades:
        return {}

    # Basic stats
    total = len(closed)
    wins = len([t for t in closed if t.get('pnl_pct', 0) > 0])
    losses = total - wins
    win_rate = (wins / total * 100) if total > 0 else 0

    # PnL
    pnl_pcts = [t.get('pnl_pct', 0) for t in closed]
    total_pnl = sum(pnl_pcts)
    gross_profit = sum(p for p in pnl_pcts if p > 0)
    gross_loss = sum(p for p in pnl_pcts if p < 0)

    avg_win = gross_profit / wins if wins > 0 else 0
    avg_loss = gross_loss / losses if losses > 0 else 0

    # Expectation
    expectancy = (win_rate/100 * avg_win) + ((1-win_rate/100) * avg_loss)

    # Streaks
    max_win_streak = 0
    max_loss_streak = 0
    temp_streak = 0
    last_result = None

    for t in closed:
        pnl = t.get('pnl_pct', 0)
        if pnl > 0:
            if last_result == 'win':
                temp_streak += 1
            else:
                temp_streak = 1
            max_win_streak = max(max_win_streak, temp_streak)
            last_result = 'win'
        else:
            if last_result == 'loss':
                temp_streak += 1
            else:
                temp_streak = 1
            max_loss_streak = max(max_loss_streak, temp_streak)
            last_result = 'loss'

    # Drawdown calculation
    equity = [initial_capital]
    for t in closed:
        equity.append(equity[-1] * (1 + t.get('pnl_pct', 0) / 100))

    peak = equity[0]
    max_dd = 0
    for e in equity:
        if e > peak:
            peak = e
        dd = (peak - e) / peak * 100 if peak > 0 else 0
        max_dd = max(max_dd, dd)

    # Risk metrics
    returns = [r/100 for r in pnl_pcts]
    if returns:
        avg_return = sum(returns) / len(returns)
        variance = sum((r - avg_return) ** 2 for r in returns) / len(returns)
        std_dev = math.sqrt(variance) if variance > 0 else 0.01
        sharpe = (avg_return - 0.02) / std_dev if std_dev > 0 else 0

        downside = [r for r in returns if r < 0]
        down_std = math.sqrt(sum(r**2 for r in downside) / len(downside)) if downside else 0.01
        sortino = (avg_return - 0) / down_std if down_std > 0 else 0
    else:
        sharpe = sortino = 0

    # Profit factor
    profit_factor = abs(gross_profit / gross_loss) if gross_loss != 0 else 0

    # Current capital
    capital = closed[-1].get('capital', initial_capital) if closed else initial_capital
    for t in trades:
        if 'capital' in t:
            capital = t['capital']

    return {
        'total_trades': total,
        'wins': wins,
        'losses': losses,
        'open_trades': len(open_trades),
        'win_rate': win_rate,
        'total_pnl': total_pnl,
        'gross_profit': gross_profit,
        'gross_loss': gross_loss,
        'avg_win': avg_win,
        'avg_loss': avg_loss,
        'expectancy': expectancy,
        'max_win_streak': max_win_streak,
        'max_loss_streak': max_loss_streak,
        'max_dd': max_dd,
        'sharpe': sharpe,
        'sortino': sortino,
        'profit_factor': profit_factor,
        'capital': capital,
        'initial_capital': initial_capital,
        'closed_trades': closed,
        'open_trades': open_trades
    }

def generate_report(name, trades_path, initial_capital=100):
    """Generate MT5-style report for a bot"""
    data = load_json(trades_path)
    trades = data.get('trades', [])
    capital = data.get('capital', initial_capital)

    m = calculate_metrics(trades, initial_capital)

    if not m:
        return f"{name}: No trades"

    total_return = ((m['capital'] / m['initial_capital']) - 1) * 100

    report = f"""📊 {name}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

💰 ACCOUNT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Initial:        ${m['initial_capital']:.2f}
Current:        ${m['capital']:.2f}
Net Profit:     ${m['capital'] - m['initial_capital']:+.2f}
Return:         {total_return:+.2f}%

📈 ACTIVITY
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Total Trades:   {m['total_trades']}
Wins:          {m['wins']}
Losses:         {m['losses']}
Open:           {m['open_trades']}
Win Rate:       {m['win_rate']:.1f}%

💵 PnL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Gross Profit:   +{m['gross_profit']:.2f}%
Gross Loss:     {m['gross_loss']:.2f}%
Net PnL:        {m['total_pnl']:+.2f}%
Profit Factor: {m['profit_factor']:.2f}

Avg Win:        +{m['avg_win']:.2f}%
Avg Loss:       {m['avg_loss']:.2f}%
Expectancy:     {m['expectancy']:+.2f}%

🔥 STREAKS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Max Wins:       {m['max_win_streak']}
Max Losses:     {m['max_loss_streak']}

📉 RISK
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Max DD:         {m['max_dd']:.2f}%
Sharpe:         {m['sharpe']:.2f}
Sortino:        {m['sortino']:.2f}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"""

    return report

def main():
    print("=== CLAWBOT MT5 REPORT ===\n")

    # Polymarket
    poly_report = generate_report("POLYMARKET", POLY_TRADES, 100)
    print(poly_report)

    # Regular (BTC/QQQ/SPY)
    monitor_report = generate_report("GHOST TO POST (BTC/QQQ)", MONITOR_TRADES, 100)
    print("\n" + monitor_report)

    # Combined
    poly_data = load_json(POLY_TRADES)
    mon_data = load_json(MONITOR_TRADES)

    poly_cap = poly_data.get('capital', 100)
    mon_cap = mon_data.get('capital', 100)
    total_cap = poly_cap + mon_cap
    total_initial = 200
    total_return = ((total_cap / total_initial) - 1) * 100

    combined = f"""

📊 COMBINED PORTFOLIO
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Initial:        ${total_initial:.2f}
Current:        ${total_cap:.2f}
Net Profit:     ${total_cap - total_initial:+.2f}
Return:         {total_return:+.2f}%

🤖 CLAWBOT
"""

    print(combined)

    # Send to Telegram
    full_msg = poly_report + "\n\n" + monitor_report + combined

    print("\nSending to Telegram...")
    send_telegram(full_msg)

if __name__ == "__main__":
    main()
