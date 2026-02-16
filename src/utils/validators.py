"""Data validation utilities for CLAWBOT."""

import pandas as pd
import numpy as np
from typing import List
from src.utils.logger import setup_logger

logger = setup_logger("CLAWBOT.validators")


class DataIntegrityError(Exception):
    """Raised when data validation fails."""
    pass


def validate_ohlcv(df: pd.DataFrame, symbol: str, timeframe: str) -> bool:
    """
    Validate OHLCV data integrity.

    Checks:
    - No missing candles (NaN values)
    - No price jumps > 6σ
    - Timestamps are monotonically increasing

    Args:
        df: DataFrame with OHLCV data
        symbol: Symbol being validated
        timeframe: Timeframe being validated

    Returns:
        True if valid

    Raises:
        DataIntegrityError: If validation fails
    """
    if df is None or df.empty:
        raise DataIntegrityError(f"{symbol} {timeframe}: Empty dataframe")

    # Check for missing values
    required_cols = ['open', 'high', 'low', 'close', 'timestamp']
    missing = [col for col in required_cols if col not in df.columns]
    if missing:
        raise DataIntegrityError(f"{symbol} {timeframe}: Missing columns: {missing}")

    if df[required_cols].isnull().any().any():
        raise DataIntegrityError(f"{symbol} {timeframe}: Missing values detected")

    # Check timestamp monotonicity
    if not df['timestamp'].is_monotonic_increasing:
        raise DataIntegrityError(f"{symbol} {timeframe}: Timestamps not monotonic")

    # Check for price jumps > 6σ
    returns = df['close'].pct_change().dropna()
    if len(returns) > 0:
        mean_ret = returns.mean()
        std_ret = returns.std()
        threshold = 6 * std_ret

        jumps = returns[abs(returns - mean_ret) > threshold]
        if len(jumps) > 0:
            raise DataIntegrityError(
                f"{symbol} {timeframe}: Price jumps > 6σ detected: {len(jumps)} jumps"
            )

    logger.debug(f"{symbol} {timeframe}: Data validation passed")
    return True


def validate_liquidity(orderbook: dict, min_depth: float, max_spread: float) -> bool:
    """
    Validate orderbook liquidity.

    Args:
        orderbook: Orderbook dictionary with bids/asks
        min_depth: Minimum required depth in USD
        max_spread: Maximum allowed spread as decimal

    Returns:
        True if liquidity sufficient

    Raises:
        DataIntegrityError: If liquidity insufficient
    """
    if not orderbook or 'bids' not in orderbook or 'asks' not in orderbook:
        raise DataIntegrityError("Invalid orderbook format")

    bids = orderbook['bids']
    asks = orderbook['asks']

    if not bids or not asks:
        raise DataIntegrityError("Empty orderbook")

    # Calculate depth (sum of top levels)
    bid_depth = sum(bid[1] for bid in bids[:5])  # Top 5 levels
    ask_depth = sum(ask[1] for ask in asks[:5])

    if bid_depth < min_depth or ask_depth < min_depth:
        raise DataIntegrityError(
            f"Insufficient depth: bid={bid_depth:.2f}, ask={ask_depth:.2f}, required={min_depth}"
        )

    # Calculate spread
    best_bid = bids[0][0]
    best_ask = asks[0][0]
    spread = (best_ask - best_bid) / best_bid

    if spread > max_spread:
        raise DataIntegrityError(
            f"Spread too wide: {spread*100:.2f}% > {max_spread*100}%"
        )

    logger.debug(f"Liquidity validated: depth={min(bid_depth, ask_depth):.2f}, spread={spread*100:.2f}%")
    return True
