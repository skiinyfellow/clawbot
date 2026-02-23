#!/usr/bin/env python3
"""Monte Carlo Simulation for TSLA Backtest"""

import numpy as np
import requests
from datetime import datetime

# TSLA backtest stats
WIN_RATE = 0.693  # 69.3%
RR = 3  # 1:3 Risk:Reward
NUM_TRADES = 88  # trades in 24h
NUM_SIMULATIONS = 50000
RISK_LEVELS = [0.01, 0.02, 0.03, 0.05, 0.10, 0.15]

np.random.seed(42)

results_by_risk = {}

print("Running Monte Carlo simulations...")
for risk in RISK_LEVELS:
    print(f"  {risk*100}% risk...")
    final_capitals = []

    for _ in range(NUM_SIMULATIONS):
        capital = 100
        for _ in range(NUM_TRADES):
            if np.random.random() < WIN_RATE:
                capital *= (1 + risk * RR)  # Win
            else:
                capital *= (1 - risk)  # Loss
        final_capitals.append(capital)

    final_capitals = np.array(final_capitals)

    # Calculate percentiles
    p10 = np.percentile(final_capitals, 10)
    p25 = np.percentile(final_capitals, 25)
    p50 = np.percentile(final_capitals, 50)
    p75 = np.percentile(final_capitals, 75)
    p90 = np.percentile(final_capitals, 90)
    bankrupt = np.sum(final_capitals < 1) / NUM_SIMULATIONS * 100
    max_dd = 0

    results_by_risk[risk] = {
        'p10': p10, 'p25': p25, 'p50': p50,
        'p75': p75, 'p90': p90, 'bankrupt': bankrupt
    }

# Send to Telegram
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
CHAT_ID = '5284661901'

msg = '''📊 TSLA MONTE CARLO SIMULATION (50K runs)

📈 Based on 24h backtest:
- Trades: 88
- Win Rate: 69.3%
- RR: 1:3

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 RESULTS BY RISK LEVEL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

for risk, r in results_by_risk.items():
    msg += f'''

{risk*100}% RISK:
  10th %: ${r['p10']:,.2f} ({((r['p10']-100)/100)*100:+.1f}%)
  25th %: ${r['p25']:,.2f} ({((r['p25']-100)/100)*100:+.1f}%)
  50th %: ${r['p50']:,.2f} ({((r['p50']-100)/100)*100:+.1f}%)
  75th %: ${r['p75']:,.2f} ({((r['p75']-100)/100)*100:+.1f}%)
  90th %: ${r['p90']:,.2f} ({((r['p90']-100)/100)*100:+.1f}%)
  Bankruptcy: {r['bankrupt']:.2f}%'''

# Best risk analysis
best_median = max(results_by_risk.items(), key=lambda x: x[1]['p50'])
msg += f'''

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🏆 BEST MEDIAN: {best_median[0]*100}% Risk
   Median Outcome: ${best_median[1]['p50']:,.2f}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT Ghost to the Post'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': CHAT_ID, 'text': msg})
print("Sent to Telegram!")
print(f"\nBest median: {best_median[0]*100}% risk -> ${best_median[1]['p50']:,.2f}")
