#!/usr/bin/env python3
"""Monte Carlo for TSLA - All Risk Levels"""

import numpy as np
import requests

def monte_carlo(trades, win_rate, risk, rr, runs=50000):
    results = []
    for _ in range(runs):
        capital = 100
        for _ in range(trades):
            if np.random.random() < win_rate:
                capital *= (1 + risk * rr)
            else:
                capital *= (1 - risk)
        results.append(capital)
    return np.array(results)

# TSLA backtest data from previous run
tsla_data = [
    {'risk': 1, 'trades': 82, 'wr': 0.65},
    {'risk': 2, 'trades': 82, 'wr': 0.65},
    {'risk': 3, 'trades': 82, 'wr': 0.65},
    {'risk': 5, 'trades': 82, 'wr': 0.65},
    {'risk': 10, 'trades': 82, 'wr': 0.65},
    {'risk': 15, 'trades': 82, 'wr': 0.65},
    {'risk': 20, 'trades': 82, 'wr': 0.65},
    {'risk': 25, 'trades': 82, 'wr': 0.65},
]

print("Running Monte Carlo (50K runs each)...")
results = []

for d in tsla_data:
    risk = d['risk'] / 100
    mc = monte_carlo(d['trades'], d['wr'], risk, 3)

    p10 = np.percentile(mc, 10)
    p25 = np.percentile(mc, 25)
    p50 = np.percentile(mc, 50)
    p75 = np.percentile(mc, 75)
    p90 = np.percentile(mc, 90)
    bankrupt = (mc < 1).sum() / len(mc) * 100

    results.append({
        'risk': d['risk'],
        'p10': p10,
        'p25': p25,
        'p50': p50,
        'p75': p75,
        'p90': p90,
        'bankrupt': bankrupt
    })
    print(f"Risk {d['risk']}%: 10th=${p10:,.0f} | 50th=${p50:,.0f} | 90th=${p90:,.0f} | Bankrupt={bankrupt:.1f}%")

TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
msg = '''📊 TSLA MONTE CARLO (50K runs)
Ghost to the Post | RR 1:3 | 82 trades

━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

for r in results:
    msg += f"\n💰 Risk {r['risk']}%"
    msg += f"\n   10th: ${r['p10']:,.0f} ({r['p10']-100:+.0f}%)"
    msg += f"\n   50th: ${r['p50']:,.0f} ({r['p50']-100:+.0f}%)"
    msg += f"\n   90th: ${r['p90']:,.0f} ({r['p90']-100:+.0f}%)"
    msg += f"\n   Bankrupt: {r['bankrupt']:.1f}%\n"

msg += '''━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT Ghost to the Post'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("\nSent!")
