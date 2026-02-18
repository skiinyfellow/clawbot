"""
Module 9 — Suspension Block Strategy

Detects suspension blocks (3-candle patterns with wick gaps + volume imbalances)
and generates trading signals based on zone fill/inversion.

Suspension Block Pattern:
- 3 consecutive candles in same direction (all bullish or all bearish)
- Wick gap: C1 high < C3 low (bullish) or C1 low > C3 high (bearish)
- Volume Imbalance 1: C1 close < C2 open (bullish) or C1 close > C2 open (bearish)
- Volume Imbalance 2: C2 close < C3 open (bullish) or C2 close > C3 open (bearish)
"""

import pandas as pd
import numpy as np
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

from src.utils.logger import setup_logger
from src.utils.indicators import Signal

logger = setup_logger("CLAWBOT.SuspensionBlocks")


@dataclass
class SuspensionBlock:
    """Represents a detected suspension block."""
    bar_index: int
    c1_index: int
    c3_index: int
    direction: str  # 'bullish' or 'bearish'
    zone_top: float
    zone_bottom: float
    eq: float  # equilibrium (midpoint)
    vi1_top: float
    vi1_bottom: float
    vi2_top: float
    vi2_bottom: float
    state: str  # 'open', 'mitigated', 'filled'
    inversed: bool
    inversion_used: bool
    fill_pct: float
    entry_bar: Optional[int] = None


def detect_suspension_blocks(df: pd.DataFrame) -> List[SuspensionBlock]:
    """
    Detect suspension blocks in OHLCV data.

    Args:
        df: DataFrame with columns [open, high, low, close, volume]

    Returns:
        List of SuspensionBlock objects
    """
    df = df.reset_index(drop=True)
    blocks: List[SuspensionBlock] = []

    for i in range(1, len(df) - 1):
        c1 = df.iloc[i - 1]
        c2 = df.iloc[i]
        c3 = df.iloc[i + 1]

        # Direction Check
        c1_bull = c1['close'] > c1['open']
        c2_bull = c2['close'] > c2['open']
        c3_bull = c3['close'] > c3['open']

        all_bullish = c1_bull and c2_bull and c3_bull
        all_bearish = (not c1_bull) and (not c2_bull) and (not c3_bull)

        if not (all_bullish or all_bearish):
            continue

        direction = 'bullish' if all_bullish else 'bearish'

        if direction == 'bullish':
            # Wick gap: C1 high < C3 low
            wick_gap = c1['high'] < c3['low']
            # Volume Imbalance 1: C1 close < C2 open (gap up)
            vi1 = c1['close'] < c2['open']
            # Volume Imbalance 2: C2 close < C3 open (gap up)
            vi2 = c2['close'] < c3['open']

            zone_bottom = c1['close']
            zone_top = c3['open']
            vi1_bottom = c1['close']
            vi1_top = c2['open']
            vi2_bottom = c2['close']
            vi2_top = c3['open']

        else:  # bearish
            # Wick gap: C1 low > C3 high
            wick_gap = c1['low'] > c3['high']
            # Volume Imbalance 1: C1 close > C2 open (gap down)
            vi1 = c1['close'] > c2['open']
            # Volume Imbalance 2: C2 close > C3 open (gap down)
            vi2 = c2['close'] > c3['open']

            zone_top = c1['close']
            zone_bottom = c3['open']
            vi1_top = c1['close']
            vi1_bottom = c2['open']
            vi2_top = c2['close']
            vi2_bottom = c3['open']

        if not (wick_gap and vi1 and vi2):
            continue

        eq = (zone_top + zone_bottom) / 2

        block = SuspensionBlock(
            bar_index=i,
            c1_index=i - 1,
            c3_index=i + 1,
            direction=direction,
            zone_top=zone_top,
            zone_bottom=zone_bottom,
            eq=eq,
            vi1_top=vi1_top,
            vi1_bottom=vi1_bottom,
            vi2_top=vi2_top,
            vi2_bottom=vi2_bottom,
            state='open',
            inversed=False,
            inversion_used=False,
            fill_pct=0.0,
            entry_bar=None
        )

        blocks.append(block)

    logger.debug(f"Detected {len(blocks)} suspension blocks")
    return blocks


def update_blocks(blocks: List[SuspensionBlock], df: pd.DataFrame,
                  inversion_window: int = 10,
                  mitigation_threshold: float = 0.01) -> List[SuspensionBlock]:
    """
    Walk forward through bars and update block state (fill/inversion).

    Args:
        blocks: List of detected suspension blocks
        df: OHLCV data
        inversion_window: Bars to check for inversion
        mitigation_threshold: Fill percentage to consider mitigated
    """
    df = df.reset_index(drop=True)

    for block in blocks:
        formation_bar = block.c3_index
        direction = block.direction
        zone_top = block.zone_top
        zone_bottom = block.zone_bottom
        zone_size = zone_top - zone_bottom

        for j in range(formation_bar + 1, len(df)):
            candle = df.iloc[j]
            bars_since = j - formation_bar

            # Inversion Check (before fill, within window)
            if not block.inversion_used and block.state == 'open' and bars_since <= inversion_window:
                if direction == 'bullish':
                    # Bearish body close below zone_bottom inverts it
                    if candle['close'] < zone_bottom and candle['close'] < candle['open']:
                        block.inversed = True
                        block.inversion_used = True
                        block.direction = 'bearish'
                        block.state = 'open'
                        block.fill_pct = 0.0
                        direction = 'bearish'
                        continue
                else:
                    # Bullish body close above zone_top inverts it
                    if candle['close'] > zone_top and candle['close'] > candle['open']:
                        block.inversed = True
                        block.inversion_used = True
                        block.direction = 'bullish'
                        block.state = 'open'
                        block.fill_pct = 0.0
                        direction = 'bullish'
                        continue

            # Fill Tracking (using body)
            if direction == 'bullish':
                # Use close for penetration tracking
                penetration = candle['close'] if candle['close'] < candle['open'] else candle['open']

                if candle['low'] <= zone_top and block.entry_bar is None:
                    block.entry_bar = j

                if zone_size > 0:
                    depth = zone_top - penetration
                    block.fill_pct = max(0.0, min(1.0, depth / zone_size))
                else:
                    block.fill_pct = 0.0

                if block.fill_pct >= 1.0 or (candle['close'] < zone_bottom):
                    block.state = 'filled'
                    break
                elif block.fill_pct >= mitigation_threshold:
                    block.state = 'mitigated'

            else:  # bearish
                penetration = candle['close'] if candle['close'] > candle['open'] else candle['open']

                if candle['high'] >= zone_bottom and block.entry_bar is None:
                    block.entry_bar = j

                if zone_size > 0:
                    depth = penetration - zone_bottom
                    block.fill_pct = max(0.0, min(1.0, depth / zone_size))
                else:
                    block.fill_pct = 0.0

                if block.fill_pct >= 1.0 or (candle['close'] > zone_top):
                    block.state = 'filled'
                    break
                elif block.fill_pct >= mitigation_threshold:
                    block.state = 'mitigated'

    return blocks


def generate_signals(blocks: List[SuspensionBlock], df: pd.DataFrame) -> pd.DataFrame:
    """
    Generate trading signals from updated blocks.

    Signal logic:
    - Bullish block: LONG at entry_bar open
    - Bearish block: SHORT at entry_bar open
    - Stop: beyond zone
    - Target: EQ (equilibrium)
    """
    df = df.reset_index(drop=True)
    signals = []

    for block in blocks:
        if block.entry_bar is None:
            continue
        if block.state == 'open' and block.fill_pct == 0.0:
            continue  # never touched

        entry_bar = block.entry_bar
        if entry_bar >= len(df):
            continue

        entry_price = df.iloc[entry_bar]['open']
        direction = block.direction
        zone_top = block.zone_top
        zone_bottom = block.zone_bottom
        eq = block.eq

        if direction == 'bullish':
            stop = zone_bottom
            target = eq
        else:
            stop = zone_top
            target = eq

        # Calculate risk/reward
        risk = abs(entry_price - stop)
        reward = abs(target - entry_price)
        rr_ratio = reward / risk if risk > 0 else 0

        signals.append({
            'formation_bar': block.bar_index,
            'entry_bar': entry_bar,
            'entry_price': entry_price,
            'direction': direction,
            'zone_top': zone_top,
            'zone_bottom': zone_bottom,
            'eq_target': target,
            'stop': stop,
            'rr_ratio': rr_ratio,
            'inversed': block.inversed,
            'state': block.state,
            'fill_pct': block.fill_pct
        })

    return pd.DataFrame(signals)


class SuspensionBlockEngine:
    """
    Suspension Block trading engine for CLAWBOT.

    Integrates with the existing 4-engine system.
    """

    def __init__(self, config_path: str = "config/config.yaml"):
        """Initialize the engine."""
        import yaml

        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        self.config = config
        self.inversion_window = config.get('suspension_blocks', {}).get('inversion_window', 10)
        self.mitigation_threshold = config.get('suspension_blocks', {}).get('mitigation_threshold', 0.01)
        self.min_rr = config.get('suspension_blocks', {}).get('min_rr_ratio', 1.5)

        self._cached_blocks: Dict[str, List[SuspensionBlock]] = {}
        self._cached_signals: Dict[str, pd.DataFrame] = {}

        logger.info(f"SuspensionBlockEngine initialized (min_rr={self.min_rr})")

    def analyze(self, df: pd.DataFrame, symbol: str) -> Dict[str, Any]:
        """
        Analyze data and return signals.

        Args:
            df: OHLCV DataFrame
            symbol: Trading symbol

        Returns:
            Dict with 'signal', 'confidence', 'details'
        """
        if len(df) < 20:
            return {
                'signal': Signal.NO_TRADE,
                'confidence': 0.0,
                'details': {'reason': 'Insufficient data'}
            }

        # Detect blocks
        blocks = detect_suspension_blocks(df)

        # Update block states
        blocks = update_blocks(
            blocks, df,
            inversion_window=self.inversion_window,
            mitigation_threshold=self.mitigation_threshold
        )

        # Generate signals
        signals = generate_signals(blocks, df)

        # Filter for actionable signals
        if len(signals) > 0:
            # Get most recent signal
            recent = signals.iloc[-1]

            # Skip if already filled
            if recent['state'] == 'filled':
                return {
                    'signal': Signal.NO_TRADE,
                    'confidence': 0.0,
                    'details': {'reason': 'Block already filled'}
                }

            # Check R:R
            if recent['rr_ratio'] < self.min_rr:
                return {
                    'signal': Signal.NO_TRADE,
                    'confidence': 0.0,
                    'details': {
                        'reason': f'RR ratio {recent["rr_ratio"]:.2f} < {self.min_rr}',
                        'rr_ratio': recent['rr_ratio']
                    }
                }

            # Convert to Signal enum
            if recent['direction'] == 'bullish':
                signal = Signal.LONG
            else:
                signal = Signal.SHORT

            # Confidence based on fill percentage and R:R
            confidence = min(1.0, recent['fill_pct'] + 0.3) * min(1.0, recent['rr_ratio'] / 3.0)

            return {
                'signal': signal,
                'confidence': confidence,
                'details': {
                    'direction': recent['direction'],
                    'entry_price': recent['entry_price'],
                    'stop': recent['stop'],
                    'target': recent['eq_target'],
                    'rr_ratio': recent['rr_ratio'],
                    'zone_top': recent['zone_top'],
                    'zone_bottom': recent['zone_bottom'],
                    'inversed': recent['inversed'],
                    'fill_pct': recent['fill_pct'],
                    'strategy': 'suspension_block'
                }
            }

        return {
            'signal': Signal.NO_TRADE,
            'confidence': 0.0,
            'details': {'reason': 'No suspension blocks detected'}
        }

    def get_open_blocks(self, df: pd.DataFrame) -> List[Dict]:
        """Get currently open (unfilled) suspension blocks."""
        blocks = detect_suspension_blocks(df)
        blocks = update_blocks(blocks, df, inversion_window=self.inversion_window)

        open_blocks = []
        for b in blocks:
            if b.state != 'filled':
                open_blocks.append({
                    'bar_index': b.bar_index,
                    'direction': b.direction,
                    'zone_top': b.zone_top,
                    'zone_bottom': b.zone_bottom,
                    'eq': b.eq,
                    'fill_pct': b.fill_pct,
                    'state': b.state
                })

        return open_blocks
