"""
Module 10 — Hourly First FVG Strategy

Detects the first Fair Value Gap (FVG) of each hour with hourly statistics.

Key logic:
- Bullish FVG: current low > 2 bars ago high
- Bearish FVG: current high < 2 bars ago low
- First FVG of each hour only
- Hourly statistics: continuation %, average range, bias
- Entry at open of first candle entering zone
"""

import pandas as pd
import numpy as np
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime

from src.utils.logger import setup_logger
from src.utils.indicators import Signal

logger = setup_logger("CLAWBOT.HourlyFVG")


# Hourly statistics arrays (from Pine Script)
HOURLY_AVG_RANGE = [
    0.140, 0.169, 0.218, 0.311, 0.268, 0.231, 0.225, 0.249,
    0.325, 0.626, 0.630, 0.493, 0.418, 0.417, 0.461, 0.503,
    0.283, 0.060, 0.242, 0.179, 0.222, 0.208, 0.172, 0.143
]

BULL_CONTINUATION = [
    69.6, 70.9, 76.0, 74.6, 73.7, 70.8, 70.4, 72.8,
    68.8, 60.1, 74.5, 74.6, 73.4, 71.0, 72.8, 68.0,
    86.1, 100.0, 80.9, 70.2, 74.7, 69.9, 72.1, 73.0
]

BEAR_CONTINUATION = [
    66.4, 67.2, 70.8, 69.4, 73.8, 68.5, 66.6, 69.3,
    66.8, 54.4, 71.9, 68.3, 68.7, 65.3, 66.9, 67.1,
    76.4, 100.0, 78.5, 65.4, 71.0, 66.8, 66.7, 67.7
]

BISI_EFFECTIVENESS = [
    74.5, 75.6, 77.5, 78.0, 78.3, 78.2, 77.4, 79.9,
    76.4, 73.1, 78.1, 81.5, 80.1, 79.5, 79.7, 74.1,
    81.0, 100.0, 70.7, 74.4, 77.8, 77.0, 76.2, 77.9
]

SIBI_EFFECTIVENESS = [
    71.1, 73.1, 75.3, 76.3, 78.6, 76.3, 75.5, 77.2,
    74.9, 68.6, 77.9, 74.9, 77.6, 75.8, 75.4, 73.9,
    74.0, 97.1, 71.2, 70.1, 76.0, 75.1, 74.2, 72.4
]

HOURLY_BULLISH_BIAS = [
    49.94, 50.40, 50.89, 51.51, 49.98, 50.28, 50.76, 52.49,
    50.18, 52.57, 51.61, 55.74, 52.60, 53.29, 53.34, 50.39,
    57.82, 51.52, 49.88, 51.53, 51.11, 51.27, 51.47, 52.92
]

HOURLY_MEDIAN_RANGE = [
    0.097, 0.123, 0.162, 0.246, 0.208, 0.177, 0.176, 0.196,
    0.241, 0.536, 0.532, 0.406, 0.337, 0.334, 0.350, 0.378,
    0.193, 0.047, 0.162, 0.127, 0.160, 0.152, 0.123, 0.102
]


@dataclass
class HourlyFVG:
    """Represents a detected hourly FVG."""
    bar_index: int
    timestamp: int
    direction: str  # 'bullish' or 'bearish'
    top: float
    bottom: float
    midpoint: float
    fvg_high: float  # The high of the gap
    fvg_low: float   # The low of the gap
    hour: int
    first_of_hour: bool = True


class HourlyFVGEngine:
    """
    Hourly First FVG trading engine.

    Detects the first FVG of each hour with statistical edge.
    """

    def __init__(self, config_path: str = "config/config.yaml"):
        """Initialize the engine."""
        import yaml

        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        self.config = config
        self.ltf_resolution = config.get('hourly_fvg', {}).get('ltf_resolution', '5')
        self.min_continuation = config.get('hourly_fvg', {}).get('min_continuation', 65.0)
        self.min_hourly_bias = config.get('hourly_fvg', {}).get('min_hourly_bias', 50.0)

        # State tracking
        self._last_hour = None
        self._hourly_fvg_found = False
        self._current_fvg: Optional[HourlyFVG] = None
        self._hourly_open: Optional[float] = None

        logger.info(f"HourlyFVGEngine initialized (ltf={self.ltf_resolution})")

    def _detect_fvg(self, df: pd.DataFrame) -> Tuple[bool, bool, Dict]:
        """
        Detect FVG patterns.

        Returns:
            (is_bullish, is_bearish, details)
        """
        if len(df) < 3:
            return False, False, {}

        # Current bar
        c0 = df.iloc[-1]
        # Bar 1 ago
        c1 = df.iloc[-2]
        # Bar 2 ago
        c2 = df.iloc[-3]

        # Bullish FVG: current low > 2 bars ago high
        bull_fvg = c0['low'] > c2['high'] and c0['close'] > c2['high']

        # Bearish FVG: current high < 2 bars ago low
        bear_fvg = c0['high'] < c2['low'] and c0['close'] < c2['low']

        details = {}

        if bull_fvg:
            details = {
                'top': c0['low'],
                'bottom': c2['high'],
                'midpoint': (c0['low'] + c2['high']) / 2,
                'fvg_high': c0['low'],
                'fvg_low': c2['high']
            }

        elif bear_fvg:
            details = {
                'top': c2['low'],
                'bottom': c0['high'],
                'midpoint': (c2['low'] + c0['high']) / 2,
                'fvg_high': c0['high'],
                'fvg_low': c2['low']
            }

        return bull_fvg, bear_fvg, details

    def _get_hour(self, df: pd.DataFrame) -> int:
        """Get current hour from dataframe index or timestamp."""
        if len(df) == 0:
            return datetime.now().hour

        last_row = df.iloc[-1]

        # Try to get timestamp from index or column
        if hasattr(df.index, 'hour'):
            return df.index[-1].hour
        elif 'timestamp' in df.columns:
            ts = last_row.get('timestamp', None)
            if ts:
                return datetime.fromtimestamp(ts / 1000).hour
        elif 'time' in df.columns:
            t = last_row.get('time', None)
            if t:
                # Assume it's a timestamp in ms
                if t > 1e10:
                    return datetime.fromtimestamp(t / 1000).hour
                else:
                    return datetime.fromtimestamp(t).hour

        return datetime.now().hour

    def _get_first_15min_direction(self, df: pd.DataFrame, hourly_open: float) -> str:
        """Determine first 15min direction."""
        if len(df) < 3 or hourly_open is None:
            return "Pending"

        # Get first ~3 candles of the hour (approximation)
        recent = df.tail(3)
        if len(recent) == 0:
            return "Pending"

        first_close = recent.iloc[0]['close']

        if first_close > hourly_open:
            return "Bullish"
        elif first_close < hourly_open:
            return "Bearish"
        else:
            return "Neutral"

    def _get_hourly_stats(self, hour: int) -> Dict:
        """Get hourly statistics for given hour."""
        if hour < 0 or hour > 23:
            hour = datetime.now().hour

        return {
            'avg_range_pct': HOURLY_AVG_RANGE[hour],
            'median_range_pct': HOURLY_MEDIAN_RANGE[hour],
            'bull_continuation': BULL_CONTINUATION[hour],
            'bear_continuation': BEAR_CONTINUATION[hour],
            'bisi_effectiveness': BISI_EFFECTIVENESS[hour],
            'sibi_effectiveness': SIBI_EFFECTIVENESS[hour],
            'bullish_bias': HOURLY_BULLISH_BIAS[hour]
        }

    def analyze(self, df: pd.DataFrame, symbol: str) -> Dict[str, Any]:
        """
        Analyze data and return signals.

        Args:
            df: OHLCV DataFrame
            symbol: Trading symbol

        Returns:
            Dict with 'signal', 'confidence', 'details'
        """
        if len(df) < 10:
            return {
                'signal': Signal.NO_TRADE,
                'confidence': 0.0,
                'details': {'reason': 'Insufficient data'}
            }

        current_hour = self._get_hour(df)
        is_new_hour = self._last_hour is None or current_hour != self._last_hour

        # Reset on new hour
        if is_new_hour:
            self._last_hour = current_hour
            self._hourly_fvg_found = False
            self._current_fvg = None
            # Set hourly open from first candle of hour
            self._hourly_open = df.iloc[0]['open']

        # Detect FVG
        is_bullish, is_bearish, fvg_details = self._detect_fvg(df)

        # Get hourly stats
        stats = self._get_hourly_stats(current_hour)

        # Check if this is the first FVG of the hour
        if not self._hourly_fvg_found and (is_bullish or is_bearish):
            self._hourly_fvg_found = True

            direction = 'bullish' if is_bullish else 'bearish'

            self._current_fvg = HourlyFVG(
                bar_index=len(df) - 1,
                timestamp=int(df.iloc[-1].get('time', 0)),
                direction=direction,
                top=fvg_details['top'],
                bottom=fvg_details['bottom'],
                midpoint=fvg_details['midpoint'],
                fvg_high=fvg_details['fvg_high'],
                fvg_low=fvg_details['fvg_low'],
                hour=current_hour,
                first_of_hour=True
            )

            logger.info(f"Hourly FVG detected: {direction} at hour {current_hour}")

        # If we have an FVG, check for entry signal
        if self._current_fvg is not None:
            fvg = self._current_fvg

            # Get continuation probability
            continuation = stats['bull_continuation'] if fvg.direction == 'bullish' else stats['bear_continuation']
            effectiveness = stats['bisi_effectiveness'] if fvg.direction == 'bullish' else stats['sibi_effectiveness']

            # Check statistical filters
            if continuation < self.min_continuation:
                return {
                    'signal': Signal.NO_TRADE,
                    'confidence': 0.0,
                    'details': {
                        'reason': f'Continuation {continuation:.1f}% < {self.min_continuation}%',
                        'continuation': continuation
                    }
                }

            if stats['bullish_bias'] < self.min_hourly_bias and fvg.direction == 'bullish':
                return {
                    'signal': Signal.NO_TRADE,
                    'confidence': 0.0,
                    'details': {
                        'reason': f'Bullish bias {stats["bullish_bias"]:.1f}% < {self.min_hourly_bias}%',
                        'bullish_bias': stats['bullish_bias']
                    }
                }

            # Calculate confidence based on stats
            confidence = (continuation / 100.0) * 0.5 + (effectiveness / 100.0) * 0.5

            # Determine entry and stop
            if fvg.direction == 'bullish':
                signal = Signal.LONG
                entry = fvg.midpoint  # Entry at midpoint
                stop = fvg.bottom
                target = fvg.top
            else:
                signal = Signal.SHORT
                entry = fvg.midpoint
                stop = fvg.top
                target = fvg.bottom

            # Calculate R:R
            risk = abs(entry - stop)
            reward = abs(target - entry)
            rr_ratio = reward / risk if risk > 0 else 0

            if rr_ratio < 1.5:
                return {
                    'signal': Signal.NO_TRADE,
                    'confidence': 0.0,
                    'details': {
                        'reason': f'RR ratio {rr_ratio:.2f} < 1.5',
                        'rr_ratio': rr_ratio
                    }
                }

            # Adjust confidence based on R:R
            confidence = confidence * min(1.0, rr_ratio / 3.0)

            return {
                'signal': signal,
                'confidence': confidence,
                'details': {
                    'direction': fvg.direction,
                    'entry_price': entry,
                    'stop': stop,
                    'target': target,
                    'rr_ratio': rr_ratio,
                    'hour': current_hour,
                    'hourly_open': self._hourly_open,
                    'continuation_pct': continuation,
                    'effectiveness_pct': effectiveness,
                    'bullish_bias': stats['bullish_bias'],
                    'avg_range_pct': stats['avg_range_pct'],
                    'top': fvg.top,
                    'bottom': fvg.bottom,
                    'midpoint': fvg.midpoint,
                    'strategy': 'hourly_fvg'
                }
            }

        # Check for first 15min direction signal
        if self._hourly_open is not None:
            first_15_dir = self._get_first_15min_direction(df, self._hourly_open)

            # If we have strong directional bias, could enter here too
            if first_15_dir != "Pending" and first_15_dir != "Neutral":
                continuation = stats['bull_continuation'] if first_15_dir == 'Bullish' else stats['bear_continuation']

                if continuation >= 70:  # High confidence
                    direction = first_15_dir.lower()
                    signal = Signal.LONG if direction == 'bullish' else Signal.SHORT

                    entry = df.iloc[-1]['close']
                    risk_pct = stats['avg_range_pct'] / 100
                    stop = self._hourly_open * (1 - risk_pct) if direction == 'bullish' else self._hourly_open * (1 + risk_pct)
                    target = self._hourly_open * (1 + risk_pct) if direction == 'bullish' else self._hourly_open * (1 - risk_pct)

                    return {
                        'signal': signal,
                        'confidence': continuation / 100 * 0.4,
                        'details': {
                            'direction': direction,
                            'entry_price': entry,
                            'stop': stop,
                            'target': target,
                            'rr_ratio': 1.0,
                            'hour': current_hour,
                            'hourly_open': self._hourly_open,
                            'first_15min': first_15_dir,
                            'continuation_pct': continuation,
                            'strategy': 'hourly_fvg_15min'
                        }
                    }

        return {
            'signal': Signal.NO_TRADE,
            'confidence': 0.0,
            'details': {'reason': 'No hourly FVG detected'}
        }

    def get_current_fvg(self) -> Optional[HourlyFVG]:
        """Get the current hourly FVG if any."""
        return self._current_fvg

    def get_hourly_stats(self, hour: int = None) -> Dict:
        """Get hourly statistics."""
        if hour is None:
            hour = datetime.now().hour
        return self._get_hourly_stats(hour)

    def reset_hour(self):
        """Reset hourly state (call at hour change)."""
        self._hourly_fvg_found = False
        self._current_fvg = None
        self._hourly_open = None
