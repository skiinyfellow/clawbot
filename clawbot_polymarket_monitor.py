"""
CLAWBOT Polymarket Monitor
Live trading monitor for Polymarket prediction markets using Ghost to the Post
"""

import os
import json
import time
import signal
import requests
from datetime import datetime
from collections import deque
from clawbot_polymarket import PolymarketClient, get_ghost_signal

# Config
CHECK_INTERVAL = 60  # seconds
LOOKBACK_CANDLES = 21
RISK_PCT = 0.03  # 3% risk
RR_MULTIPLIER = 3  # 1:3 risk:reward
MIN_VOLUME = 100000  # Min $100k volume
MAX_MARKETS = 10
HISTORY_SIZE = 50  # Price history length

# State
running = True
capital = 100.0  # Paper trading capital
trades = []
price_history = {}  # token_id -> deque of prices


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")


def save_trades():
    with open("tmp/clawbot_polymarket_trades.json", "w") as f:
        json.dump({"trades": trades, "capital": capital, "start_time": None}, f, indent=2)


def load_trades():
    global capital, trades
    try:
        with open("tmp/clawbot_polymarket_trades.json", "r") as f:
            data = json.load(f)
            capital = data.get("capital", 100.0)
            trades = data.get("trades", [])
    except:
        pass


def get_market_price(client, market):
    """Get YES token price from market"""
    outcome_prices = market.get("outcomePrices", "[]")
    if outcome_prices and outcome_prices != "[]":
        try:
            prices = json.loads(outcome_prices.replace("'", '"'))
            if market.get("outcome") == "Yes":
                return float(prices[0])
            elif market.get("outcome") == "No":
                return float(prices[1])
        except:
            pass

    # Try via token_id
    token_id = market.get("tokenId")
    if token_id:
        return client.get_price(token_id)
    return 0.0


def signal_handler(sig, frame):
    global running
    log("Shutting down...")
    running = False


def main():
    global running, capital, price_history

    log("=== CLAWBOT POLYMARKET PAPER TRADING ===")
    log(f"Risk: {RISK_PCT*100}% | RR: 1:{RR_MULTIPLIER}")
    log(f"Min Volume: ${MIN_VOLUME:,}")

    client = PolymarketClient()
    load_trades()

    log(f"Loaded {len(trades)} trades, capital: ${capital:.2f}")

    # Track which markets we're watching
    watched_markets = {}

    while running:
        try:
            # Get trending markets
            markets = client.get_trending_markets(limit=50)

            # Group by condition_id (YES/NO pairs)
            condition_groups = {}
            for m in markets:
                volume = float(m.get("volume", 0) or 0)
                if volume < MIN_VOLUME:
                    continue

                cond_id = m.get("conditionId")
                if not cond_id:
                    continue

                if cond_id not in condition_groups:
                    condition_groups[cond_id] = {"question": m.get("question"), "markets": [], "volume": volume}
                condition_groups[cond_id]["markets"].append(m)

            # Process each condition group
            for cond_id, group in condition_groups.items():
                if len(group["markets"]) < 2:
                    continue  # Need both YES and NO

                # Get YES market
                yes_market = None
                no_market = None
                for m in group["markets"]:
                    if m.get("outcome") == "Yes":
                        yes_market = m
                    elif m.get("outcome") == "No":
                        no_market = m

                if not yes_market or not no_market:
                    continue

                token_id = yes_market.get("tokenId")
                if not token_id:
                    continue

                # Initialize price history if needed
                if token_id not in price_history:
                    price_history[token_id] = deque(maxlen=HISTORY_SIZE)

                # Get current price
                price = get_market_price(client, yes_market)
                if price <= 0:
                    continue

                price_history[token_id].append(price)

                # Need enough history
                if len(price_history[token_id]) < LOOKBACK_CANDLES:
                    continue

                # Check for ghost signal
                prices = list(price_history[token_id])
                signal_info = get_ghost_signal(prices, LOOKBACK_CANDLES)

                if signal_info:
                    direction = signal_info["direction"]
                    log(f"🎯 SIGNAL: {group['question'][:50]}...")
                    log(f"   Type: {signal_info['type']} | Dir: {direction} | Price: ${price:.4f}")

                    # Paper trade
                    entry = price
                    atr = price * 0.02  # Approximate ATR as 2% (binary options are volatile)

                    if direction == "LONG":  # Buy YES
                        stop = entry - atr
                        target = entry + atr * RR_MULTIPLIER
                    else:  # SHORT - Buy NO (sell YES)
                        stop = entry + atr
                        target = entry - atr * RR_MULTIPLIER

                    # Position sizing
                    risk_amount = capital * RISK_PCT
                    position_size = risk_amount / abs(entry - stop)  # In terms of probability units

                    trade = {
                        "time": datetime.now().isoformat(),
                        "question": group["question"],
                        "token_id": token_id,
                        "direction": direction,
                        "entry": entry,
                        "stop": stop,
                        "target": target,
                        "position_size": position_size,
                        "status": "OPEN",
                        "volume": group["volume"]
                    }
                    trades.append(trade)
                    save_trades()

                    log(f"   📝 Trade opened: {direction}")
                    log(f"   Entry: ${entry:.4f} | Stop: ${stop:.4f} | Target: ${target:.4f}")

                    # Clear history after trade to avoid duplicate signals
                    price_history[token_id].clear()

            time.sleep(CHECK_INTERVAL)

        except KeyboardInterrupt:
            break
        except Exception as e:
            log(f"Error: {e}")
            time.sleep(CHECK_INTERVAL)

    log(f"\nFinal capital: ${capital:.2f}")
    log(f"Total trades: {len(trades)}")


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal_handler)
    main()
