"""
CLAWBOT Polymarket Integration
Autonomous trading on Polymarket prediction markets using Ghost to the Post strategy
"""

import os
import json
import time
import requests
from datetime import datetime
from typing import Dict, List, Optional, Tuple

# Gamma API for market data
GAMMA_URL = "https://gamma-api.polymarket.com"
CLOB_URL = "https://clob.polymarket.com"


class PolymarketClient:
    def __init__(self, private_key: str = None):
        self.private_key = private_key or os.getenv("POLYGON_WALLET_PRIVATE_KEY")
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})

    def get_markets(self, limit: int = 100, closed: bool = False) -> List[Dict]:
        """Get all markets from Polymarket"""
        url = f"{GAMMA_URL}/markets"
        params = {"limit": limit, "closed": closed}
        try:
            resp = self.session.get(url, params=params)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            print(f"Error fetching markets: {e}")
            return []

    def get_markets_by_condition(self, condition_id: str) -> List[Dict]:
        """Get markets by condition ID"""
        url = f"{GAMMA_URL}/markets"
        params = {"conditionId": condition_id}
        try:
            resp = self.session.get(url, params=params)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            print(f"Error fetching markets by condition: {e}")
            return []

    def get_orderbook(self, token_id: str) -> Dict:
        """Get orderbook for a market"""
        url = f"{CLOB_URL}/orderbook/{token_id}"
        try:
            resp = self.session.get(url)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            print(f"Error fetching orderbook: {e}")
            return {}

    def get_price(self, token_id: str) -> float:
        """Get current price (best bid/ask)"""
        if not token_id:
            return 0.0
        orderbook = self.get_orderbook(token_id)
        if not orderbook:
            return 0.0

        bids = orderbook.get("bids", [])
        asks = orderbook.get("asks", [])

        best_bid = float(bids[0]["price"]) if bids else 0.0
        best_ask = float(asks[0]["price"]) if asks else 1.0

        if best_bid and best_ask:
            return (best_bid + best_ask) / 2
        return best_bid or best_ask or 0.0

    def get_price_from_market(self, market: Dict) -> float:
        """Get current price from market data (best bid/ask or last trade)"""
        # Try best bid/ask first
        best_bid = market.get("bestBid")
        best_ask = market.get("bestAsk")

        if best_bid and best_ask:
            return (float(best_bid) + float(best_ask)) / 2

        # Fall back to last trade price
        last_price = market.get("lastTradePrice")
        if last_price:
            return float(last_price)

        # Try outcome prices
        outcome_prices = market.get("outcomePrices")
        if outcome_prices and outcome_prices != "[]":
            try:
                prices = json.loads(outcome_prices.replace("'", '"'))
                # For binary markets, typically [yes_price, no_price]
                return float(prices[0]) if prices else 0.0
            except:
                pass

        # Try clobTokenIds to fetch orderbook
        clob_token_ids = market.get("clobTokenIds")
        if clob_token_ids:
            try:
                token_ids = json.loads(clob_token_ids)
                if token_ids:
                    return self.get_price(token_ids[0])
            except:
                pass

        return 0.0

    def get_best_price(self, token_id: str) -> Tuple[float, float]:
        """Get best bid and ask"""
        orderbook = self.get_orderbook(token_id)
        if not orderbook:
            return 0.0, 1.0

        bids = orderbook.get("bids", [])
        asks = orderbook.get("asks", [])

        best_bid = float(bids[0]["price"]) if bids else 0.0
        best_ask = float(asks[0]["price"]) if asks else 1.0

        return best_bid, best_ask

    def get_market_info(self, condition_id: str = None, question: str = None) -> Optional[Dict]:
        """Get market info by condition ID or question"""
        if condition_id:
            markets = self.get_markets_by_condition(condition_id)
        elif question:
            # Search by question
            url = f"{GAMMA_URL}/markets"
            params = {"question": question}
            try:
                resp = self.session.get(url, params=params)
                resp.raise_for_status()
                markets = resp.json()
            except:
                return None
        else:
            return None

        if markets:
            return markets[0]
        return None

    def get_token_ids(self, condition_id: str) -> List[str]:
        """Get YES/NO token IDs for a condition"""
        markets = self.get_markets_by_condition(condition_id)
        if not markets:
            return []

        tokens = []
        for m in markets:
            if m.get("outcome") == "Yes":
                tokens.append(m.get("tokenId"))
            elif m.get("outcome") == "No":
                tokens.append(m.get("tokenId"))
        return tokens

    def get_active_markets(self, category: str = None, limit: int = 50) -> List[Dict]:
        """Get active trading markets"""
        markets = self.get_markets(limit=limit, closed=False)

        # Filter by volume and active
        active = []
        for m in markets:
            volume = float(m.get("volume", 0) or 0)
            if volume > 1000:  # At least $1000 volume
                if category is None or m.get("category", "").lower() == category.lower():
                    active.append(m)

        return active

    def get_trending_markets(self, limit: int = 20) -> List[Dict]:
        """Get trending markets by volume"""
        markets = self.get_active_markets(limit=200)
        # Sort by volume descending
        markets.sort(key=lambda x: float(x.get("volume", 0) or 0), reverse=True)
        return markets[:limit]

    def get_token_id(self, market: Dict) -> Optional[str]:
        """Get the YES token ID for a market"""
        # Try clobTokenIds first
        clob_token_ids = market.get("clobTokenIds")
        if clob_token_ids:
            try:
                token_ids = json.loads(clob_token_ids)
                if token_ids:
                    # First is typically YES
                    return token_ids[0]
            except:
                pass
        return None


def get_ghost_signal(prices: List[float], lookback: int = 21) -> Optional[Dict]:
    """
    Ghost to the Post signal detection for binary markets

    SWING_LOW (YES price low) = BUY YES (LONG)
    SWING_HIGH (YES price high) = BUY NO / Sell YES (SHORT)

    Returns signal dict or None
    """
    if len(prices) < lookback:
        return None

    current_price = prices[-1]
    lookback_prices = prices[-lookback:]

    # Calculate swing highs and lows
    max_price = max(lookback_prices)
    min_price = min(lookback_prices)

    # Check for swing high (local peak)
    if current_price >= max_price and len(lookback_prices) >= lookback:
        # Verify it's a swing high (check both sides)
        if len(prices) >= lookback:
            left_prices = prices[-(lookback*2):-lookback]
            if max_price > max(left_prices) if left_prices else True:
                return {
                    "type": "SWING_HIGH",
                    "direction": "SHORT",  # Short YES (bet against)
                    "price": current_price,
                    "strength": (current_price - min_price) / (max_price - min_price) if max_price > min_price else 0
                }

    # Check for swing low (local bottom)
    if current_price <= min_price and len(lookback_prices) >= lookback:
        if len(prices) >= lookback:
            left_prices = prices[-(lookback*2):-lookback]
            if min_price < min(left_prices) if left_prices else True:
                return {
                    "type": "SWING_LOW",
                    "direction": "LONG",  # Long YES (bet for)
                    "price": current_price,
                    "strength": (max_price - current_price) / (max_price - min_price) if max_price > min_price else 0
                }

    return None


def fetch_price_history(client: PolymarketClient, token_id: str, hours: int = 24) -> List[float]:
    """Fetch price history for a token"""
    # Polymarket doesn't have a direct history API
    # We'll need to use WebSocket or poll periodically
    # For now, return current price repeated (placeholder)
    current = client.get_price(token_id)
    return [current] * 100  # Placeholder


# Test
if __name__ == "__main__":
    client = PolymarketClient()

    print("=== Polymarket Integration ===")
    print("\nFetching trending markets...")

    markets = client.get_trending_markets(limit=10)
    for m in markets:
        print(f"- {m.get('question', 'N/A')[:60]}...")
        print(f"  Volume: ${float(m.get('volume', 0)):,.0f}")
        print(f"  Price: {m.get('outcomePrices', 'N/A')}")

    print("\nDone!")
