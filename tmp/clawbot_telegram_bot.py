#!/usr/bin/env python3
"""
CLAWBOT Telegram Command Bot
Receives commands and controls the monitor
"""

import os
import sys
import json
import math
import requests
import signal
import time
from pathlib import Path

# Add tmp to path
sys.path.insert(0, str(Path(__file__).parent))

# Load env
from dotenv import load_dotenv
load_dotenv()

TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
CHAT_ID = os.getenv('TELEGRAM_CHAT_ID')

TRADES_FILE = "/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_paper_trades.json"
BITGET_TRADES_FILE = "/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_bitget_trades.json"
POLY_TRADES_FILE = "/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_poly_trades.json"
MONITOR_PID_FILE = "/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_monitor.pid"

def log(msg):
    print(f"[TG Bot] {msg}")

def send_msg(msg):
    if not TOKEN or not CHAT_ID:
        log("Missing Telegram credentials")
        return
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    try:
        requests.post(url, json={'chat_id': CHAT_ID, 'text': msg}, timeout=10)
    except Exception as e:
        log(f"Send error: {e}")

def get_status():
    try:
        with open(TRADES_FILE) as f:
            gate_data = json.load(f)
        gate_capital = gate_data.get('capital', 0)
        gate_trades = gate_data.get('trades', [])
        gate_open = [t for t in gate_trades if t.get('status') == 'OPEN']

        # Bitget
        try:
            with open(BITGET_TRADES_FILE) as f:
                bitget_data = json.load(f)
            bitget_capital = bitget_data.get('capital', 0)
            bitget_trades = bitget_data.get('trades', [])
            bitget_open = [t for t in bitget_trades if t.get('status') == 'OPEN']
        except:
            bitget_capital = 0
            bitget_trades = []
            bitget_open = []

        msg = f"""📊 CLAWBOT STATUS

GATE.IO: ${gate_capital:.2f}
BITGET: ${bitget_capital:.2f}
Total: ${gate_capital + bitget_capital:.2f}

Gate Trades: {len(gate_trades)} | Open: {len(gate_open)}
Bitget Trades: {len(bitget_trades)} | Open: {len(bitget_open)}
"""

        if gate_open:
            msg += "\n[GATE] "
            for t in gate_open:
                msg += f"\n{t['symbol']} {t['direction']} @ ${t['entry']:.2f}"

        if bitget_open:
            msg += "\n[BITGET] "
            for t in bitget_open:
                msg += f"\n{t['symbol']} {t['direction']} @ ${t['entry']:.2f}"

        return msg
    except Exception as e:
        return f"Error: {e}"

def calculate_metrics(trades, initial_capital=100):
    """Calculate comprehensive trading metrics"""
    if not trades:
        return {}

    closed = [t for t in trades if t.get('status') in ['CLOSED', 'TAKE_PROFIT', 'STOPPED', 'WON', 'LOSS']]
    open_trades = [t for t in trades if t.get('status') == 'OPEN']

    if not closed and not open_trades:
        return {}

    total = len(closed)
    wins = len([t for t in closed if t.get('pnl_pct', 0) > 0])
    losses = total - wins
    win_rate = (wins / total * 100) if total > 0 else 0

    pnl_pcts = [t.get('pnl_pct', 0) for t in closed]
    total_pnl = sum(pnl_pcts)
    gross_profit = sum(p for p in pnl_pcts if p > 0)
    gross_loss = sum(p for p in pnl_pcts if p < 0)

    avg_win = gross_profit / wins if wins > 0 else 0
    avg_loss = gross_loss / losses if losses > 0 else 0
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

    # Drawdown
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

    profit_factor = abs(gross_profit / gross_loss) if gross_loss != 0 else 0

    capital = closed[-1].get('capital', initial_capital) if closed else initial_capital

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

def get_detailed_report():
    """Generate detailed MT5-style report for both exchanges"""
    try:
        # Gate
        with open(TRADES_FILE) as f:
            gate_data = json.load(f)
        gate_trades = gate_data.get('trades', [])
        gate_capital = gate_data.get('capital', 100)

        # Bitget
        try:
            with open(BITGET_TRADES_FILE) as f:
                bitget_data = json.load(f)
            bitget_trades = bitget_data.get('trades', [])
            bitget_capital = bitget_data.get('capital', 100)
        except:
            bitget_trades = []
            bitget_capital = 100

        if not gate_trades and not bitget_trades:
            return "No trades yet"

        # Gate metrics
        m_gate = calculate_metrics(gate_trades, 100) if gate_trades else {}
        m_bitget = calculate_metrics(bitget_trades, 100) if bitget_trades else {}

        gate_return = ((gate_capital / 100) - 1) * 100 if gate_capital else 0
        bitget_return = ((bitget_capital / 100) - 1) * 100 if bitget_capital else 0

        total_capital = gate_capital + bitget_capital
        total_return = ((total_capital / 200) - 1) * 100

        report = f"""📊 CLAWBOT PORTFOLIO REPORT

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💰 CAPITAL (Combined)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Started: $200
Current: ${total_capital:.2f}
Return: {total_return:+.2f}%

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
GATE.IO
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Capital: ${gate_capital:.2f} ({gate_return:+.1f}%)
"""

        if m_gate:
            report += f"Trades: {m_gate['total_trades']} | WR: {m_gate['win_rate']:.1f}%\n"
            report += f"Wins: {m_gate['wins']} | Losses: {m_gate['losses']}\n"

        report += f"""━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
BITGET
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Capital: ${bitget_capital:.2f} ({bitget_return:+.1f}%)
"""

        if m_bitget:
            report += f"Trades: {m_bitget['total_trades']} | WR: {m_bitget['win_rate']:.1f}%\n"
            report += f"Wins: {m_bitget['wins']} | Losses: {m_bitget['losses']}\n"

        report += f"""━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Risk: 15% | RR: 1:3
🤖 CLAWBOT - Ghost to Post
"""

        return report
        symbol_stats = {}
        for t in m['closed_trades']:
            sym = t.get('symbol', 'UNKNOWN')
            if sym not in symbol_stats:
                symbol_stats[sym] = {'wins': 0, 'trades': 0, 'pnl': 0}
            symbol_stats[sym]['trades'] += 1
            symbol_stats[sym]['pnl'] += t.get('pnl_pct', 0)
            if t.get('pnl_pct', 0) > 0:
                symbol_stats[sym]['wins'] += 1

        sym_breakdown = ""
        for sym, stats in sorted(symbol_stats.items()):
            wr = stats['wins'] / stats['trades'] * 100 if stats['trades'] > 0 else 0
            sym_breakdown += f"\n{sym}: {stats['trades']} trades, {wr:.0f}% WR, {stats['pnl']:+.1f}%"

        # Recent trades
        recent = m['closed_trades'][-5:] if m['closed_trades'] else []
        recent_str = ""
        for t in recent:
            pnl = t.get('pnl_pct', 0)
            sym = t.get('symbol', '')[:3]
            recent_str += f"\n{sym} {t.get('direction', '')}: {pnl:+.1f}%"

        report = f"""📊 GHOST TO POST - DETAILED REPORT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

💰 ACCOUNT SUMMARY
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Initial Capital:     ${m['initial_capital']:.2f}
Current Capital:     ${m['capital']:.2f}
Net Profit:          ${m['capital'] - m['initial_capital']:+.2f}
Total Return:        {total_return:+.2f}%

📈 TRADING ACTIVITY
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Total Trades:        {m['total_trades']}
Wins:               {m['wins']}
Losses:             {m['losses']}
Open Positions:      {m['open_trades']}
Win Rate:            {m['win_rate']:.1f}%

💵 PROFIT ANALYSIS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Gross Profit:        +{m['gross_profit']:.2f}%
Gross Loss:          {m['gross_loss']:.2f}%
Net Profit:          {m['total_pnl']:+.2f}%
Profit Factor:       {m['profit_factor']:.2f}

Avg Win:            +{m['avg_win']:.2f}%
Avg Loss:           {m['avg_loss']:.2f}%
Expectancy:          {m['expectancy']:+.2f}%

🔥 STREAKS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Max Win Streak:      {m['max_win_streak']}
Max Loss Streak:     {m['max_loss_streak']}

📉 RISK METRICS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Max Drawdown:        {m['max_dd']:.2f}%
Sharpe Ratio:        {m['sharpe']:.2f}
Sortino Ratio:       {m['sortino']:.2f}

📊 BY SYMBOL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{sym_breakdown}

📋 RECENT TRADES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{recent_str}

⚙️ CONFIGURATION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Risk/Trade:          5%
Risk:Reward:         1:3
Symbols:             BTC-USD, QQQ, SPY

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 CLAWBOT - Ghost to Post
"""

        return report

    except Exception as e:
        return f"Error: {e}"

def get_poly_report():
    """Generate Polymarket report"""
    try:
        with open(POLY_TRADES_FILE) as f:
            data = json.load(f)
        trades = data.get('trades', [])
        capital = data.get('capital', 100)

        if not trades:
            return "Polymarket: No trades"

        closed = [t for t in trades if t.get('status') in ['CLOSED', 'TAKE_PROFIT', 'STOPPED']]
        open_trades = [t for t in trades if t.get('status') == 'OPEN']

        wins = len([t for t in closed if t.get('pnl_pct', 0) > 0])
        win_rate = wins / len(closed) * 100 if closed else 0
        total_pnl = sum(t.get('pnl_pct', 0) for t in closed)

        return f"""📊 POLYMARKET
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Capital: ${capital:.2f}
Trades: {len(closed)} closed | {len(open_trades)} open
Win Rate: {win_rate:.1f}%
Net PnL: {total_pnl:+.1f}%

Open: {len(open_trades)} position(s)
Entry: <$0.30 | RR: 2:1"""
    except:
        return "Polymarket: No data"

def restart_monitor():
    os.system("pkill -f 'clawbot_monitor_v2.py' 2>/dev/null")
    time.sleep(2)
    os.system("cd /home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp && python3 clawbot_monitor_v2.py > monitor.log 2>&1 &")
    return "🔄 Monitor restarted (BTC/QQQ/SPY)"

def stop_monitor():
    os.system("pkill -f 'clawbot_monitor_v2.py' 2>/dev/null")
    return "⏹️ Monitor stopped"

def reset_capital(amount=100):
    try:
        with open(TRADES_FILE) as f:
            data = json.load(f)
        data['capital'] = amount
        data['trades'] = []
        with open(TRADES_FILE, 'w') as f:
            json.dump(data, f, indent=2)
        return f"✅ Capital reset to ${amount}"
    except Exception as e:
        return f"Error: {e}"

def handle_command(text):
    text = text.strip().lower()

    if text == '/status' or text == 'status':
        return get_status()
    elif text == '/report' or text == 'report':
        return get_detailed_report()
    elif text == '/poly' or text == 'poly':
        return get_poly_report()
    elif text == '/start' or text == 'start':
        return """🤖 CLAWBOT Bot Ready

Commands:
/status - Quick status
/report - Detailed MT5 report
/poly - Polymarket status
/restart - Restart monitor
/stop - Stop monitor
/reset - Reset capital to $100"""
    elif text == '/restart' or text == 'restart':
        return restart_monitor()
    elif text == '/stop' or text == 'stop':
        return stop_monitor()
    elif text == '/reset' or text == 'reset':
        return reset_capital()
    else:
        return "Unknown. Use: /status, /report, /poly, /restart, /stop, /reset"

def main():
    if not TOKEN:
        log("No Telegram token found")
        return

    log("CLAWBOT Telegram Bot starting...")

    offset = 0
    url = f"https://api.telegram.org/bot{TOKEN}/getUpdates"
    try:
        resp = requests.get(url, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            if data.get('ok'):
                last_update = data.get('result', [])
                if last_update:
                    offset = last_update[-1].get('update_id', 0) + 1
    except:
        offset = 0

    log(f"Starting with offset {offset}")

    while True:
        try:
            url = f"https://api.telegram.org/bot{TOKEN}/getUpdates?timeout=60"
            if offset > 0:
                url += f"&offset={offset}"

            resp = requests.get(url, timeout=65)
            if resp.status_code == 200:
                data = resp.json()
                if data.get('ok'):
                    for update in data.get('result', []):
                        offset = update.get('update_id', 0) + 1

                        if 'message' in update:
                            msg = update['message']
                            text = msg.get('text', '')
                            chat = msg.get('chat', {})
                            user_chat_id = str(chat.get('id', ''))

                            if CHAT_ID and user_chat_id != CHAT_ID:
                                continue

                            log(f"Command: {text}")
                            response = handle_command(text)
                            send_msg(response)

            time.sleep(1)
        except Exception as e:
            log(f"Error: {e}")
            time.sleep(5)

if __name__ == "__main__":
    main()
