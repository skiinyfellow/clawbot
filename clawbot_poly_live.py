#!/usr/bin/env python3
"""
CLAWBOT Polymarket BTC 5m/15m Binary Trading Bot
- ONLY trades BTC 5-minute or 15-minute binary markets
- Entry: YES < 0.30 or NO < 0.30
- Exit: 2:1 Risk:Reward
"""

import requests
import json
import time
import os
import sys
import websocket
import threading
from datetime import datetime, timedelta
from pathlib import Path

# Add parent to path for dotenv
sys.path.insert(0, str(Path(__file__).parent.parent))
from dotenv import load_dotenv
load_dotenv()

# Config
POLY_WS = "wss://clob.polymarket.com/ws"
GAMMA_API = "https://gamma-api.polymarket.com/markets"
POLL_INTERVAL = 15  # Check every 15 seconds
TRADE_LOG = "tmp/clawbot_poly_trades.json"

# Telegram Config
TELEGRAM_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID')

# Trading Config
ENTRY_THRESHOLD = 0.30
RISK_REWARD = 2.0
RISK_PCT = 0.10
CAPITAL = 100.0

# State
ws = None
running = False
current_prices = {}
traded_markets = set()

def load_trades():
    try:
        with open(TRADE_LOG) as f:
            data = json.load(f)
            return data.get('trades', []), data.get('capital', CAPITAL)
    except:
        return [], CAPITAL

def save_trades(trades, capital):
    with open(TRADE_LOG, 'w') as f:
        json.dump({'trades': trades, 'capital': capital}, f, indent=2)

def send_telegram(msg):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print(f"[TG] {msg[:50]}...")
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, json={'chat_id': TELEGRAM_CHAT_ID, 'text': msg}, timeout=10)
    except Exception as e:
        print(f"[TG] Error: {e}")

def get_next_expiry(minutes=5):
    """Get the next expiry timestamp"""
    now = datetime.utcnow()
    # Round up to next X minutes
    minutes_to_add = minutes - (now.minute % minutes)
    if minutes_to_add == minutes:
        minutes_to_add = 0
    next_expiry = now + timedelta(minutes=minutes_to_add)
    next_expiry = next_expiry.replace(second=0, microsecond=0)
    return next_expiry.strftime("%Y-%m-%dT%H:%M:%SZ")

def find_btc_time_markets(minutes=5):
    """Find BTC markets expiring at the next X minute mark"""
    try:
        resp = requests.get(GAMMA_API, params={"limit": 1000, "closed": False})
        markets = resp.json() if resp.status_code == 200 else []

        target_expiry = get_next_expiry(minutes)
        print(f"[DEBUG] Looking for markets expiring at: {target_expiry}")

        btc_markets = []
        for m in markets:
            q = m.get("question", "").lower()
            end_date = m.get("endDate", "")

            # Must have BTC
            has_btc = any(kw in q for kw in ['btc', 'bitcoin', '$btc'])

            # Must match target expiry (hour:minute)
            if has_btc and target_expiry[:16] in end_date[:16]:
                btc_markets.append(m)
                print(f"[DEBUG] Found: {m.get('question', '')[:50]}")

        return btc_markets
    except Exception as e:
        print(f"Error finding markets: {e}")
        return []

def get_market_price(market):
    best_bid = market.get("bestBid")
    best_ask = market.get("bestAsk")
    last = market.get("lastTradePrice")

    outcome_prices = market.get("outcomePrices")
    yes_price = 0

    if outcome_prices and outcome_prices != "[]":
        try:
            prices = json.loads(outcome_prices.replace("'", '"'))
            if prices:
                yes_price = float(prices[0])
        except:
            pass

    if best_bid and best_ask:
        yes_price = (float(best_bid) + float(best_ask)) / 2
    elif last:
        yes_price = float(last)

    no_price = 1 - yes_price if yes_price > 0 else 0
    return yes_price, no_price

def check_trade_signal(market, price_data=None):
    market_id = market.get("id", "")
    if not market_id or market_id in traded_markets:
        return None

    if price_data:
        yes_price = price_data.get("yes", 0)
        no_price = price_data.get("no", 0)
    else:
        yes_price, no_price = get_market_price(market)

    if yes_price == 0:
        return None

    direction = None
    entry_price = 0

    if yes_price < ENTRY_THRESHOLD:
        direction = "BUY_YES"
        entry_price = yes_price
    elif no_price < ENTRY_THRESHOLD:
        direction = "BUY_NO"
        entry_price = no_price

    if not direction:
        return None

    trades, capital = load_trades()
    position_size = (capital * RISK_PCT) / entry_price if entry_price > 0 else 0

    if direction == "BUY_YES":
        stop_price = entry_price * 0.5
        target_price = entry_price * 2
    else:
        stop_price = entry_price * 0.5
        target_price = entry_price * 2

    return {
        "market_id": market_id,
        "question": market.get("question", ""),
        "direction": direction,
        "entry": entry_price,
        "stop": stop_price,
        "target": target_price,
        "position_size": position_size,
        "rr": RISK_REWARD
    }

def execute_trade(signal):
    trades, capital = load_trades()
    market_id = signal["market_id"]

    traded_markets.add(market_id)
    risk_amount = capital * RISK_PCT

    trade = {
        "time": datetime.now().isoformat(),
        "market_id": market_id,
        "question": signal["question"][:80],
        "direction": signal["direction"],
        "entry": signal["entry"],
        "stop": signal["stop"],
        "target": signal["target"],
        "position_size": signal["position_size"],
        "risk_amount": risk_amount,
        "status": "OPEN"
    }

    trades.append(trade)
    save_trades(trades, capital)

    msg = f"""🎯 TRADE OPENED

{signal['direction']}: {signal['question'][:50]}...
Entry: ${signal['entry']:.4f}
Target: ${signal['target']:.4f}
RR: {signal['rr']}:1"""

    send_telegram(msg)
    print(f"\n>>> TRADE: {signal['direction']} {signal['question'][:40]}...")
    return trade

# WebSocket handlers
def on_message(ws, message):
    global current_prices
    try:
        data = json.loads(message)
        if data.get("type") == "market":
            market_data = data.get("data", {})
            if market_data:
                market = market_data.get("market", "")
                yes_bid = market_data.get("yes_bid")
                yes_ask = market_data.get("yes_ask")

                if yes_bid and yes_ask:
                    yes_mid = (float(yes_bid) + float(yes_ask)) / 2
                    current_prices[market] = {
                        "yes": yes_mid,
                        "no": 1 - yes_mid
                    }

                    # Check for signals
                    markets = find_btc_time_markets(5) + find_btc_time_markets(15)
                    for m in markets:
                        mid = m.get("id") or m.get("conditionId")
                        if mid == market:
                            signal = check_trade_signal(m, current_prices[market])
                            if signal:
                                execute_trade(signal)
                            break
    except:
        pass

def on_error(ws, error):
    print(f"WS Error: {error}")

def on_close(ws, close_status_code, close_msg):
    print("WebSocket closed")
    global running
    if running:
        time.sleep(5)
        connect_ws()

def on_open(ws):
    print("WebSocket connected")
    # Subscribe to 5min and 15min markets
    for mins in [5, 15]:
        markets = find_btc_time_markets(mins)
        for m in markets:
            market_id = m.get("id") or m.get("conditionId")
            if market_id:
                ws.send(json.dumps({
                    "type": "subscribe",
                    "channel": "market",
                    "market": market_id
                }))

def connect_ws():
    global ws, running
    running = True
    ws = websocket.WebSocketApp(POLY_WS,
                                on_message=on_message,
                                on_error=on_error,
                                on_close=on_close,
                                on_open=on_open)
    ws.run_forever()

def poll_markets():
    """Continuously poll for new markets"""
    global running
    last_expiry = None

    while running:
        try:
            # Check if expiry changed (new 5-min window)
            current_expiry = get_next_expiry(5)

            if current_expiry != last_expiry:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] New expiry window: {current_expiry}")
                last_expiry = current_expiry

                # Find markets
                for mins in [5, 15]:
                    markets = find_btc_time_markets(mins)
                    if markets:
                        print(f"  Found {len(markets)} {mins}-min BTC markets")

                        # Get prices from REST
                        for m in markets:
                            yes, no = get_market_price(m)
                            print(f"    {m.get('question', '')[:40]}: YES={yes:.4f} NO={no:.4f}")

                            signal = check_trade_signal(m)
                            if signal:
                                execute_trade(signal)

                # Reconnect WS to subscribe to new markets
                if ws:
                    ws.close()
                    time.sleep(1)
                    ws_thread = threading.Thread(target=connect_ws, daemon=True)
                    ws_thread.start()

        except Exception as e:
            print(f"Poll error: {e}")

        time.sleep(POLL_INTERVAL)

def main():
    global running
    print("=== POLYMARKET BTC 5m/15m BOT ===")
    print(f"Entry: BTC binaries < {ENTRY_THRESHOLD}")
    print(f"RR: {RISK_REWARD}:1")

    if TELEGRAM_TOKEN:
        send_telegram("🤖 BTC 5m/15m Bot Started\nEntry: <$0.30\nRR: 2:1")

    # Load existing
    trades, capital = load_trades()
    for t in trades:
        if 'market_id' in t:
            traded_markets.add(t['market_id'])

    running = True

    # Start WebSocket in background
    ws_thread = threading.Thread(target=connect_ws, daemon=True)
    ws_thread.start()

    # Start polling in background
    poll_thread = threading.Thread(target=poll_markets, daemon=True)
    poll_thread.start()

    # Main loop - print status
    while running:
        try:
            time.sleep(30)
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Monitoring for BTC 5m/15m markets...")
        except KeyboardInterrupt:
            running = False
            send_telegram("🛑 Bot Stopped")
            break

if __name__ == "__main__":
    main()
