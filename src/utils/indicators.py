"""Technical indicators for Liquidity Fade Engine."""

import pandas as pd
import numpy as np
from enum import Enum
from typing import Tuple, Optional


class Signal(Enum):
    """Trading signal types."""
    LONG = "LONG"
    SHORT = "SHORT"
    NO_TRADE = "NO_TRADE"


class Trend(Enum):
    """Trend direction."""
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"
    NEUTRAL = "NEUTRAL"


def detect_fvg(df: pd.DataFrame) -> pd.Series:
    """
    Detect Fair Value Gaps.

    Bullish FVG: Low(i) > High(i-2)
    Bearish FVG: High(i) < Low(i-2)

    Returns:
        Series with 1 (bullish), -1 (bearish), 0 (none)
    """
    fvg = pd.Series(0, index=df.index)

    for i in range(2, len(df)):
        # Bullish FVG
        if df['low'].iloc[i] > df['high'].iloc[i-2]:
            fvg.iloc[i] = 1
        # Bearish FVG
        elif df['high'].iloc[i] < df['low'].iloc[i-2]:
            fvg.iloc[i] = -1

    return fvg


def detect_swing_highs(df: pd.DataFrame) -> pd.Series:
    """
    Detect swing highs.

    Swing High: High(i) > High(i-1) AND High(i) > High(i+1)
    """
    swing = pd.Series(0, index=df.index)

    for i in range(1, len(df) - 1):
        if (df['high'].iloc[i] > df['high'].iloc[i-1] and
            df['high'].iloc[i] > df['high'].iloc[i+1]):
            swing.iloc[i] = 1

    return swing


def detect_swing_lows(df: pd.DataFrame) -> pd.Series:
    """
    Detect swing lows.

    Swing Low: Low(i) < Low(i-1) AND Low(i) < Low(i+1)
    """
    swing = pd.Series(0, index=df.index)

    for i in range(1, len(df) - 1):
        if (df['low'].iloc[i] < df['low'].iloc[i-1] and
            df['low'].iloc[i] < df['low'].iloc[i+1]):
            swing.iloc[i] = 1

    return swing


def detect_sweep_up(df: pd.DataFrame, swing_highs: pd.Series) -> pd.Series:
    """
    Detect upward liquidity sweeps.

    Sweep Up: High breaks last SwingHigh and closes below
    """
    sweep = pd.Series(0, index=df.index)

    last_swing_high = None
    for i in range(1, len(df)):
        # Update last swing high
        if swing_highs.iloc[i-1] == 1:
            last_swing_high = df['high'].iloc[i-1]

        if last_swing_high is not None:
            # Check if high broke swing high
            if df['high'].iloc[i] > last_swing_high:
                # Check if closed below (rejection)
                if df['close'].iloc[i] < last_swing_high:
                    sweep.iloc[i] = 1
                # Update swing high
                last_swing_high = df['high'].iloc[i]

    return sweep


def detect_sweep_down(df: pd.DataFrame, swing_lows: pd.Series) -> pd.Series:
    """
    Detect downward liquidity sweeps.

    Sweep Down: Low breaks last SwingLow and closes above
    """
    sweep = pd.Series(0, index=df.index)

    last_swing_low = None
    for i in range(1, len(df)):
        # Update last swing low
        if swing_lows.iloc[i-1] == 1:
            last_swing_low = df['low'].iloc[i-1]

        if last_swing_low is not None:
            # Check if low broke swing low
            if df['low'].iloc[i] < last_swing_low:
                # Check if closed above (rejection)
                if df['close'].iloc[i] > last_swing_low:
                    sweep.iloc[i] = 1
                # Update swing low
                last_swing_low = df['low'].iloc[i]

    return sweep


def detect_rejection_wick(df: pd.DataFrame) -> pd.Series:
    """
    Detect rejection wicks.

    Wick > 2× candle body
    """
    wick = pd.Series(0, index=df.index)

    for i in range(len(df)):
        body = abs(df['close'].iloc[i] - df['open'].iloc[i])

        if df['close'].iloc[i] >= df['open'].iloc[i]:
            # Bullish candle - upper wick
            upper_wick = df['high'].iloc[i] - df['close'].iloc[i]
            if upper_wick > 2 * body:
                wick.iloc[i] = 1  # Bullish wick
        else:
            # Bearish candle - lower wick
            lower_wick = df['open'].iloc[i] - df['low'].iloc[i]
            if lower_wick > 2 * body:
                wick.iloc[i] = -1  # Bearish wick

    return wick


def find_liquidity_grab_with_fvg(df: pd.DataFrame) -> dict:
    """
    Find liquidity grab and the FIRST FVG after it.

    Logic:
    1. Find liquidity grab (sweep up = grab to highs, sweep down = grab to lows)
    2. Find FIRST FVG after the grab
    3. Return trigger info

    Sweep Up (Liquidity Grab High): High breaks last SwingHigh and closes BELOW
    Sweep Down (Liquidity Grab Low): Low breaks last SwingLow and closes ABOVE

    FVG after Sweep Up (bearish): First bearish FVG after grab = SHORT trigger
    FVG after Sweep Down (bullish): First bullish FVG after grab = LONG trigger

    Returns:
        dict with 'trigger' (Signal), 'grab_type', 'fvg_index', 'grab_index', 'details'
    """
    if len(df) < 10:
        return {'trigger': Signal.NO_TRADE, 'grab_type': None, 'fvg_index': None, 'grab_index': None, 'details': {}}

    # Get swing levels
    swing_highs = detect_swing_highs(df)
    swing_lows = detect_swing_lows(df)
    fvg = detect_fvg(df)

    # Find liquidity grabs (sweeps)
    grab_up_indices = []  # Sweep up = grab to highs (bearish)
    grab_down_indices = []  # Sweep down = grab to lows (bullish)

    last_swing_high = None
    last_swing_low = None

    for i in range(2, len(df)):
        # Track swing levels
        if swing_highs.iloc[i-1] == 1:
            last_swing_high = df['high'].iloc[i-1]
        if swing_lows.iloc[i-1] == 1:
            last_swing_low = df['low'].iloc[i-1]

        # Sweep Up: High breaks swing high, closes below (liquidity grab at highs)
        if last_swing_high is not None and df['high'].iloc[i] > last_swing_high:
            if df['close'].iloc[i] < last_swing_high:  # Rejected
                grab_up_indices.append(i)
            last_swing_high = df['high'].iloc[i]  # Update

        # Sweep Down: Low breaks swing low, closes above (liquidity grab at lows)
        if last_swing_low is not None and df['low'].iloc[i] < last_swing_low:
            if df['close'].iloc[i] > last_swing_low:  # Rejected
                grab_down_indices.append(i)
            last_swing_low = df['low'].iloc[i]  # Update

    # Get latest grab
    latest_grab_up = grab_up_indices[-1] if grab_up_indices else None
    latest_grab_down = grab_down_indices[-1] if grab_down_indices else None

    # Find first FVG AFTER the grab
    # After sweep up (bearish grab) = look for bearish FVG
    # After sweep down (bullish grab) = look for bullish FVG

    trigger = Signal.NO_TRADE
    grab_type = None
    fvg_index = None
    grab_index = None

    # Check latest grab up (bearish) - look for first bearish FVG after
    if latest_grab_up is not None:
        for i in range(latest_grab_up + 1, len(df)):
            if fvg.iloc[i] == -1:  # Bearish FVG
                trigger = Signal.SHORT
                grab_type = "GRAB_HIGH"
                fvg_index = i
                grab_index = latest_grab_up
                break

    # Check latest grab down (bullish) - look for first bullish FVG after
    if latest_grab_down is not None:
        for i in range(latest_grab_down + 1, len(df)):
            if fvg.iloc[i] == 1:  # Bullish FVG
                trigger = Signal.LONG
                grab_type = "GRAB_LOW"
                fvg_index = i
                grab_index = latest_grab_down
                break

    # Prefer the more recent grab
    if latest_grab_up is not None and latest_grab_down is not None:
        if latest_grab_up > latest_grab_down:
            # Re-check grab up
            trigger = Signal.NO_TRADE
            for i in range(latest_grab_up + 1, len(df)):
                if fvg.iloc[i] == -1:
                    trigger = Signal.SHORT
                    grab_type = "GRAB_HIGH"
                    fvg_index = i
                    grab_index = latest_grab_up
                    break
        else:
            # Re-check grab down
            trigger = Signal.NO_TRADE
            for i in range(latest_grab_down + 1, len(df)):
                if fvg.iloc[i] == 1:
                    trigger = Signal.LONG
                    grab_type = "GRAB_LOW"
                    fvg_index = i
                    grab_index = latest_grab_down
                    break

    details = {
        'grab_up_count': len(grab_up_indices),
        'grab_down_count': len(grab_down_indices),
        'latest_grab_up': latest_grab_up,
        'latest_grab_down': latest_grab_down,
        'fvg_after_grab': fvg_index,
        'price_at_grab': df['close'].iloc[grab_index].item() if grab_index else None
    }

    return {
        'trigger': trigger,
        'grab_type': grab_type,
        'fvg_index': fvg_index,
        'grab_index': grab_index,
        'details': details
    }


def detect_trend(df: pd.DataFrame, lookback: int = 20) -> Trend:
    """
    Detect trend using EMA crossover.

    Returns:
        Trend enum
    """
    if len(df) < lookback:
        return Trend.NEUTRAL

    # Simple EMA-based trend
    ema_fast = df['close'].ewm(span=8, adjust=False).mean()
    ema_slow = df['close'].ewm(span=21, adjust=False).mean()

    if ema_fast.iloc[-1] > ema_slow.iloc[-1]:
        return Trend.BULLISH
    elif ema_fast.iloc[-1] < ema_slow.iloc[-1]:
        return Trend.BEARISH

    return Trend.NEUTRAL


def calculate_momentum(df: pd.DataFrame, period: int = 14) -> float:
    """
    Calculate momentum score.

    Returns:
        Momentum value between -1 and 1
    """
    if len(df) < period:
        return 0.0

    # RSI-like momentum
    deltas = df['close'].diff()
    gains = deltas.clip(lower=0).rolling(window=period).mean()
    losses = (-deltas.clip(upper=0)).rolling(window=period).mean()

    rs = gains / losses.replace(0, 0.0001)
    rsi = 100 - (100 / (1 + rs))

    # Handle NaN
    rsi_val = rsi.iloc[-1]
    if pd.isna(rsi_val):
        return 0.0

    # Normalize to -1 to 1
    momentum = (rsi_val - 50) / 50

    return momentum


def calculate_volatility(df: pd.DataFrame, period: int = 20) -> float:
    """
    Calculate volatility score.

    Returns:
        Volatility value between 0 and 1
    """
    if len(df) < period:
        return 0.5

    returns = df['close'].pct_change().dropna()
    volatility = returns.rolling(window=period).std().iloc[-1]

    # Handle NaN
    if pd.isna(volatility):
        return 0.5

    # Normalize (typical crypto volatility range 0.01 to 0.10)
    normalized_vol = min(max(volatility / 0.10, 0), 1)

    return normalized_vol
