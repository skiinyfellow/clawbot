"""
Module 4 — Polymarket Execution Bridge

Executes trades on Polymarket via LMSR.
"""

import json
import os
import time
from typing import Dict, Optional, Tuple
from dataclasses import dataclass
import requests
import yaml
import numpy as np

from src.utils.logger import setup_logger
from src.utils.validators import validate_liquidity, DataIntegrityError

logger = setup_logger("CLAWBOT.M4Polymarket")


@dataclass
class OrderBook:
    """Order book data."""
    bids: list      # [(price, size), ...]
    asks: list      # [(price, size), ...]
    spread: float
    depth: float


@dataclass
class LMSRState:
    """LMSR market state."""
    prices: list       # Current prices
    quantities: list  # Current quantities
    liquidity: float   # Liquidity parameter b


@dataclass
class TradeResult:
    """Trade execution result."""
    success: bool
    order_id: Optional[str]
    filled_price: float
    filled_quantity: float
    message: str


class PolymarketBridge:
    """Bridge to Polymarket for probability markets."""

    def __init__(self, config_path: str = "config/config.yaml"):
        """Initialize Polymarket bridge."""
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        self.config = config['polymarket']
        self.endpoint = self.config['endpoint']
        self.api_key = self.config.get('api_key', '') or os.environ.get('POLYMARKET_API_KEY', '')
        self.api_secret = self.config.get('api_secret', '') or os.environ.get('POLYMARKET_API_SECRET', '')
        self.min_depth = self.config['min_depth']
        self.max_spread = self.config['max_spread']

        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        })

        if self.api_key:
            self.session.headers['Authorization'] = f'Bearer {self.api_key}'

        # Mock mode for prototype (no real API key)
        self.mock_mode = not bool(self.api_key)
        logger.info(f"Polymarket Bridge initialized (mock_mode={self.mock_mode})")

    def get_orderbook(self, market_id: str) -> OrderBook:
        """
        Get orderbook for a market.

        Args:
            market_id: Polymarket market ID

        Returns:
            OrderBook object

        Raises:
            DataIntegrityError: If liquidity insufficient
        """
        if self.mock_mode:
            return self._mock_orderbook(market_id)

        # Real API call
        url = f"{self.endpoint}/markets/{market_id}/orderbook"
        response = self.session.get(url, timeout=10)
        response.raise_for_status()

        data = response.json()
        orderbook = OrderBook(
            bids=data.get('bids', []),
            asks=data.get('asks', []),
            spread=0.0,
            depth=0.0
        )

        # Calculate spread and depth
        if orderbook.bids and orderbook.asks:
            orderbook.spread = (orderbook.asks[0][0] - orderbook.bids[0][0])
            orderbook.depth = sum(b[1] for b in orderbook.bids[:5])

        # Validate liquidity
        validate_liquidity(
            {'bids': orderbook.bids, 'asks': orderbook.asks},
            self.min_depth,
            self.max_spread
        )

        return orderbook

    def _mock_orderbook(self, market_id: str) -> OrderBook:
        """Generate mock orderbook for testing."""
        # Generate realistic spread around 0.5
        base_price = 0.5
        spread_pct = np.random.uniform(0.002, 0.01)

        bids = []
        asks = []

        for i in range(10):
            # Bids (lower prices)
            bid_price = base_price - (i * spread_pct * base_price)
            bid_size = np.random.uniform(1000, 10000)
            bids.append([round(bid_price, 4), round(bid_size, 2)])

            # Asks (higher prices)
            ask_price = base_price + ((i + 1) * spread_pct * base_price)
            ask_size = np.random.uniform(1000, 10000)
            asks.append([round(ask_price, 4), round(ask_size, 2)])

        return OrderBook(
            bids=bids,
            asks=asks,
            spread=asks[0][0] - bids[0][0],
            depth=sum(b[1] for b in bids[:5])
        )

    def get_market_price(self, market_id: str) -> float:
        """
        Get current market price (mid-price).

        Args:
            market_id: Polymarket market ID

        Returns:
            Current price (0 to 1)
        """
        orderbook = self.get_orderbook(market_id)

        if not orderbook.bids or not orderbook.asks:
            raise DataIntegrityError("Empty orderbook")

        mid_price = (orderbook.bids[0][0] + orderbook.asks[0][0]) / 2
        logger.debug(f"Market {market_id}: mid_price={mid_price:.4f}")

        return mid_price

    def calculate_lmsr_price(
        self,
        quantities: list,
        liquidity: float = 10000.0
    ) -> list:
        """
        Calculate LMSR prices from quantities.

        Formula:
        p_i = exp(q_i / b) / Σ exp(q_j / b)

        Args:
            quantities: List of quantities for each outcome
            liquidity: Liquidity parameter b

        Returns:
            List of prices for each outcome
        """
        q = np.array(quantities)
        exp_q = np.exp(q / liquidity)
        prices = exp_q / exp_q.sum()

        return prices.tolist()

    def calculate_order_size(
        self,
        target_price: float,
        current_prices: list,
        liquidity: float = 10000.0
    ) -> float:
        """
        Calculate order size needed to move price to target.

        Args:
            target_price: Target price (0 to 1)
            current_prices: Current LMSR prices
            liquidity: Liquidity parameter b

        Returns:
            Required quantity change
        """
        if target_price <= 0 or target_price >= 1:
            return 0.0

        # Inverse LMSR: q = b * ln(p * Σ exp(q/b))
        # Simplified approximation
        current_sum = np.sum(np.exp(np.array(current_prices) / liquidity))
        target_sum = target_price * np.exp(target_price / liquidity) / (1 - target_price)

        # Approximate order size
        q_change = liquidity * np.log(target_sum / current_sum)

        return float(q_change)

    def place_order(
        self,
        market_id: str,
        outcome: int,
        amount: float,
        side: str  # 'buy' or 'sell'
    ) -> TradeResult:
        """
        Place an order on Polymarket.

        Args:
            market_id: Market ID
            outcome: Outcome index (0 or 1)
            amount: Order amount in USD
            side: 'buy' or 'sell'

        Returns:
            TradeResult
        """
        if self.mock_mode:
            return self._mock_trade(market_id, outcome, amount, side)

        # Real API call
        url = f"{self.endpoint}/orders"
        payload = {
            'market_id': market_id,
            'outcome': outcome,
            'amount': amount,
            'side': side
        }

        try:
            response = self.session.post(url, json=payload, timeout=30)
            response.raise_for_status()

            data = response.json()

            return TradeResult(
                success=True,
                order_id=data.get('id'),
                filled_price=data.get('price', 0.5),
                filled_quantity=data.get('filledAmount', amount),
                message="Order filled"
            )

        except requests.exceptions.RequestException as e:
            logger.error(f"Order failed: {e}")
            return TradeResult(
                success=False,
                order_id=None,
                filled_price=0.0,
                filled_quantity=0.0,
                message=str(e)
            )

    def _mock_trade(
        self,
        market_id: str,
        outcome: int,
        amount: float,
        side: str
    ) -> TradeResult:
        """Mock trade execution for testing."""
        # Simulate slippage
        orderbook = self._mock_orderbook(market_id)
        fill_price = orderbook.asks[0][0] if side == 'buy' else orderbook.bids[0][0]

        # Add small slippage
        slippage = np.random.uniform(-0.005, 0.005)
        fill_price = max(0.01, min(0.99, fill_price + slippage))

        logger.info(
            f"MOCK TRADE: {side} ${amount:.2f} @ {fill_price:.4f} "
            f"(market: {market_id})"
        )

        return TradeResult(
            success=True,
            order_id=f"mock_{int(time.time())}",
            filled_price=fill_price,
            filled_quantity=amount / fill_price,
            message="Mock trade executed"
        )

    def check_liquidity(self, market_id: str) -> bool:
        """
        Check if market has sufficient liquidity.

        Args:
            market_id: Market ID

        Returns:
            True if liquidity sufficient
        """
        try:
            orderbook = self.get_orderbook(market_id)

            if orderbook.depth < self.min_depth:
                logger.warning(f"Insufficient depth: {orderbook.depth} < {self.min_depth}")
                return False

            if orderbook.spread / orderbook.bids[0][0] > self.max_spread:
                logger.warning(f"Spread too wide: {orderbook.spread:.4f}")
                return False

            return True

        except DataIntegrityError:
            return False

    def get_markets(self, filter_type: str = None) -> list:
        """
        Get available markets.

        Args:
            filter_type: Optional filter (e.g., 'crypto', 'politics')

        Returns:
            List of market dictionaries
        """
        if self.mock_mode:
            return self._mock_markets()

        url = f"{self.endpoint}/markets"
        params = {}
        if filter_type:
            params['type'] = filter_type

        response = self.session.get(url, params=params, timeout=10)
        response.raise_for_status()

        return response.json()

    def _mock_markets(self) -> list:
        """Generate mock markets for testing."""
        return [
            {
                'id': 'btc-50k-2024',
                'question': 'Will BTC reach $50k by Dec 2024?',
                'description': 'Bitcoin price prediction',
                'volume': 2500000,
                'liquidity': 500000
            },
            {
                'id': 'nasdaq-20k-2024',
                'question': 'Will NASDAQ reach 20k by Dec 2024?',
                'description': 'NASDAQ index prediction',
                'volume': 1800000,
                'liquidity': 350000
            }
        ]
