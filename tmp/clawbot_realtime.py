#!/usr/bin/env python3
"""
CLAWBOT Real-Time Data Module
Uses CCXT for live market data + Polymarket API
"""

import ccxt
import requests
import json
import os
from datetime import datetime

# CCXT - Real-time exchange data (no account needed)
EXCHANGES = {
    'binance': {'id': 'binance', 'has': {'fetchOHLCV': True}},
    'coinbase': {'id': 'coinbase', 'has': {'fetchOHLCV': True}},
}

def get_live_ohlcv(symbol='BTC/USDT', timeframe='5m', exchange='binance', limit=100):
    """Get real-time OHLCV data from exchange"""
    try:
        exchange_class = getattr(ccxt, exchange)({
            'enableRateLimit': True,
            'options': {'defaultType': 'spot'}
        })
        ohlcv = exchange_class.fetch_ohlcv(symbol, timeframe, limit=limit)
        return ohlcv
    except Exception as e:
        print(f"Error fetching {symbol} from {exchange}: {e}")
        return None

def get_live_ticker(symbol='BTC/USDT', exchange='binance'):
    """Get real-time ticker data"""
    try:
        exchange_class = getattr(ccxt, exchange)({
            'enableRateLimit': True,
        })
        ticker = exchange_class.fetch_ticker(symbol)
        return {
            'symbol': ticker['symbol'],
            'last': ticker['last'],
            'bid': ticker['bid'],
            'ask': ticker['ask'],
            'high': ticker['high'],
            'low': ticker['low'],
            'volume': ticker['baseVolume'],
            'timestamp': ticker['timestamp']
        }
    except Exception as e:
        print(f"Error fetching ticker: {e}")
        return None

# ===== POLYMARKET API =====

# Use Gamma API for current markets
POLYMARKET_GAMMA_API = "https://gamma-api.polymarket.com"
POLYMARKET_CLOB_API = "https://clob.polymarket.com"

def get_gamma_markets(closed=False, limit=100):
    """Get markets from Gamma API (current markets)"""
    try:
        url = f"{POLYMARKET_GAMMA_API}/markets"
        params = {'closed': str(closed).lower(), 'limit': limit}
        resp = requests.get(url, params=params, timeout=10)
        if resp.status_code == 200:
            return resp.json()
    except Exception as e:
        print(f"Gamma API error: {e}")
    return []

def get_clob_markets(active=True):
    """Get markets from CLOB API (may be stale)"""
    try:
        url = f"{POLYMARKET_CLOB_API}/markets"
        params = {'active': str(active).lower()} if active else {}
        resp = requests.get(url, params=params, timeout=10)
        if resp.status_code == 200:
            return resp.json()
    except Exception as e:
        print(f"CLOB API error: {e}")
    return None

def get_token_price(token_id):
    """Get current price for a token"""
    try:
        url = f"{POLYMARKET_CLOB_API}/price"
        resp = requests.get(url, params={'tokenId': token_id}, timeout=10)
        if resp.status_code == 200:
            return resp.json()
    except Exception as e:
        print(f"Price API error: {e}")
    return None

def get_order_book(token_id):
    """Get order book for a token"""
    try:
        url = f"{POLYMARKET_API}/orderbook"
        resp = requests.get(url, params={'tokenId': token_id}, timeout=10)
        if resp.status_code == 200:
            return resp.json()
    except Exception as e:
        print(f"Orderbook error: {e}")
    return None

def find_btc_up_down_markets():
    """Find Bitcoin Up/Down markets on Polymarket using Gamma API"""
    markets = get_gamma_markets(closed=False, limit=200)
    if not markets:
        return []

    btc_markets = []
    for m in markets:
        question = m.get('question', '').lower()
        # Look for crypto up/down markets
        if ('up or down' in question or 'up/down' in question or 'higher' in question or 'lower' in question):
            if 'bitcoin' in question or 'btc' in question:
                clob = m.get('clobTokenIds', [])
                if clob:
                    token_id = clob[0] if isinstance(clob, list) else clob
                    price_data = get_token_price(token_id)
                    if price_data:
                        m['yes_price'] = float(price_data.get('price', 0.5))
                        m['no_price'] = 1 - m['yes_price']
                        m['token_id'] = token_id
                        btc_markets.append(m)

    return btc_markets

def find_all_crypto_markets():
    """Find all crypto markets on Polymarket"""
    markets = get_gamma_markets(closed=False, limit=200)
    if not markets:
        return []

    crypto_markets = []
    for m in markets:
        question = m.get('question', '').lower()
        volume = float(m.get('volume', 0) or 0)
        if any(x in question for x in ['bitcoin', 'btc', 'crypto', 'ethereum', 'eth', 'solana', 'sol']):
            if volume > 1000:  # Minimum volume filter
                clob = m.get('clobTokenIds', [])
                if clob:
                    token_id = clob[0] if isinstance(clob, list) else clob
                    price_data = get_token_price(token_id)
                    if price_data:
                        m['yes_price'] = float(price_data.get('price', 0.5))
                        m['no_price'] = 1 - m['yes_price']
                        m['token_id'] = token_id
                        m['volume'] = volume
                        crypto_markets.append(m)

    return crypto_markets

def test_live_data():
    """Test all connections"""
    print("=" * 50)
    print("CLAWBOT REAL-TIME DATA TEST")
    print("=" * 50)

    # Try different exchanges
    exchanges_to_try = ['bybit', 'kucoin', 'okx', 'gate']
    success = False

    for exchange_id in exchanges_to_try:
        print(f"\n[1] Testing {exchange_id}...")
        try:
            exchange_class = getattr(ccxt, exchange_id)({'enableRateLimit': True})
            ticker = exchange_class.fetch_ticker('BTC/USDT')
            print(f"    BTC/USDT: ${ticker['last']:,.2f}")
            print(f"    Bid: ${ticker['bid']:,.2f} | Ask: ${ticker['ask']:,.2f}")
            success = True
            break
        except Exception as e:
            print(f"    {exchange_id} failed: {str(e)[:50]}")

    # Test Polymarket - Gamma API for current markets
    print("\n[3] Testing Polymarket Gamma API...")
    markets = get_gamma_markets(closed=False, limit=50)
    if markets:
        print(f"    Total active markets: {len(markets)}")

        # Find crypto markets
        crypto = find_all_crypto_markets()
        if crypto:
            print(f"\n    Found {len(crypto)} CRYPTO markets:")
            for m in crypto[:5]:
                q = m.get('question', '')[:55]
                print(f"    - {q}")
                print(f"      YES: ${m.get('yes_price', 0):.4f} | NO: ${m.get('no_price', 0):.4f} | Vol: ${m.get('volume', 0):,.0f}")
        else:
            print("    No crypto markets found")

        # Show top markets by volume
        print(f"\n    Top markets by volume:")
        top = sorted(markets, key=lambda x: float(x.get('volume', 0) or 0), reverse=True)[:5]
        for m in top:
            print(f"    - {m.get('question', '')[:55]}")
            print(f"      Vol: ${float(m.get('volume', 0) or 0):,.0f}")
    else:
        print("    Could not fetch markets")

    print("\n" + "=" * 50)

if __name__ == "__main__":
    test_live_data()
