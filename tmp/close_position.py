#!/usr/bin/env python3
"""Close open position and restart with multiple symbols at 1% risk"""

import json

# Close the open position manually
with open('/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_paper_trades.json') as f:
    data = json.load(f)

# Find and close open position
for t in data['trades']:
    if t.get('status') == 'OPEN':
        t['status'] = 'CLOSED_MANUAL'
        t['close_time'] = '2026-02-22T00:00:00'
        print(f"Closed: {t['direction']} @ ${t['entry']}")

with open('/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_paper_trades.json', 'w') as f:
    json.dump(data, f, indent=2)

print("Position closed!")
print(f"Capital remains: ${data['capital']}")
