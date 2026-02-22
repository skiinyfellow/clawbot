"""
Module 2 — Liquidity Fade Engine

Detects liquidity sweeps, FVGs, and generates fade signals.
"""

import pandas as pd
import numpy as np
from typing import Dict, Tuple, Optional
from dataclasses import dataclass
import yaml

from src.utils.logger import setup_logger
from src.utils.indicators import (
    Signal,
    Trend,
    detect_fvg,
    detect_swing_highs,
    detect_swing_lows,
    detect_sweep_up,
    detect_sweep_down,
    detect_rejection_wick,
    detect_trend,
    calculate_momentum,
    calculate_volatility,
    find_liquidity_grab_with_fvg
)

logger = setup_logger("CLAWBOT.M2Fade")


@dataclass
class FadeSignal:
    """Liquidity fade signal."""
    signal: Signal
    confidence: float  # 0-1
    timeframe: str
    symbol: str
    details: dict


class LiquidityFadeEngine:
    """Detects liquidity sweeps and generates fade signals."""

    def __init__(self, config_path: str = "config/config.yaml"):
        """Initialize fade engine with config."""
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        self.trading_config = config.get('trading', {})
        logger.info("Liquidity Fade Engine initialized")

    def analyze_timeframe(
        self,
        df: pd.DataFrame,
        symbol: str,
        timeframe: str
    ) -> FadeSignal:
        """
        Analyze a single timeframe for fade signals.

        Args:
            df: OHLCV DataFrame
            symbol: Trading symbol
            timeframe: Timeframe identifier

        Returns:
            FadeSignal with decision
        """
        if len(df) < 20:
            return FadeSignal(
                signal=Signal.NO_TRADE,
                confidence=0.0,
                timeframe=timeframe,
                symbol=symbol,
                details={"reason": "Insufficient data"}
            )

        # Detect components
        fvg = detect_fvg(df)
        swing_highs = detect_swing_highs(df)
        swing_lows = detect_swing_lows(df)
        sweep_up = detect_sweep_up(df, swing_highs)
        sweep_down = detect_sweep_down(df, swing_lows)
        rejection_wick = detect_rejection_wick(df)
        trend = detect_trend(df)

        # Get latest values
        latest_idx = -1
        current_fvg = fvg.iloc[latest_idx]
        current_sweep_up = sweep_up.iloc[latest_idx]
        current_sweep_down = sweep_down.iloc[latest_idx]
        current_wick = rejection_wick.iloc[latest_idx]

        # Determine signal
        signal = Signal.NO_TRADE
        confidence = 0.0
        details = {
            "fvg": current_fvg,
            "sweep_up": current_sweep_up,
            "sweep_down": current_sweep_down,
            "wick": current_wick,
            "trend": trend.value
        }

        # LONG: Down-sweep + bullish FVG + bullish wick + HTF bullish
        if (current_sweep_down == 1 and
            current_fvg == 1 and
            current_wick == 1 and
            trend == Trend.BULLISH):
            signal = Signal.LONG
            confidence = self._calculate_confidence(
                fvg=current_fvg,
                sweep=current_sweep_down,
                wick=current_wick,
                trend_bullish=True
            )
            details["reason"] = "Down-sweep with bullish FVG, wick, and trend"

        # SHORT: Up-sweep + bearish FVG + bearish wick + HTF bearish
        elif (current_sweep_up == 1 and
              current_fvg == -1 and
              current_wick == -1 and
              trend == Trend.BEARISH):
            signal = Signal.SHORT
            confidence = self._calculate_confidence(
                fvg=current_fvg,
                sweep=current_sweep_up,
                wick=current_wick,
                trend_bullish=False
            )
            details["reason"] = "Up-sweep with bearish FVG, wick, and trend"

        else:
            details["reason"] = "Conditions not met for fade"

        logger.debug(
            f"{symbol} {timeframe}: {signal.value} "
            f"(confidence: {confidence:.2%}, trend: {trend.value})"
        )

        return FadeSignal(
            signal=signal,
            confidence=confidence,
            timeframe=timeframe,
            symbol=symbol,
            details=details
        )

    def analyze_liquidity_grab_trigger(
        self,
        df: pd.DataFrame,
        symbol: str,
        timeframe: str
    ) -> FadeSignal:
        """
        NEW: Sequential trigger logic - Liquidity Grab -> First FVG -> Check Polymarket

        Flow:
        1. Find liquidity grab (sweep up to highs, sweep down to lows)
        2. Find FIRST FVG after the grab
        3. This is the trigger to check Polymarket opportunities

        Args:
            df: OHLCV DataFrame
            symbol: Trading symbol
            timeframe: Timeframe identifier

        Returns:
            FadeSignal with trigger decision
        """
        if len(df) < 20:
            return FadeSignal(
                signal=Signal.NO_TRADE,
                confidence=0.0,
                timeframe=timeframe,
                symbol=symbol,
                details={"reason": "Insufficient data"}
            )

        # Use the new sequential trigger logic
        result = find_liquidity_grab_with_fvg(df)

        trigger = result['trigger']
        grab_type = result['grab_type']
        details = result['details']

        # Calculate confidence based on how fresh the trigger is
        confidence = 0.0

        if trigger != Signal.NO_TRADE:
            # Freshness: how recent is the grab?
            grab_idx = result.get('grab_index')
            fvg_idx = result.get('fvg_index')

            if grab_idx is not None and fvg_idx is not None:
                # More recent = higher confidence
                bars_since_fvg = len(df) - 1 - fvg_idx

                if bars_since_fvg <= 3:
                    confidence = 0.90
                elif bars_since_fvg <= 5:
                    confidence = 0.75
                elif bars_since_fvg <= 10:
                    confidence = 0.60
                else:
                    confidence = 0.40

            details['trigger_reason'] = f"{grab_type} -> First FVG after grab"
            logger.info(
                f"{symbol} {timeframe}: TRIGGER {trigger.value} "
                f"(grab_type: {grab_type}, confidence: {confidence:.0%})"
            )
        else:
            details['trigger_reason'] = "No liquidity grab + FVG pattern"

        return FadeSignal(
            signal=trigger,
            confidence=confidence,
            timeframe=timeframe,
            symbol=symbol,
            details=details
        )

    def _calculate_confidence(
        self,
        fvg: int,
        sweep: int,
        wick: int,
        trend_bullish: bool
    ) -> float:
        """Calculate signal confidence score."""
        score = 0.0

        # FVG contributes 30%
        if fvg != 0:
            score += 0.30

        # Sweep contributes 30%
        if sweep == 1:
            score += 0.30

        # Wick contributes 20%
        if wick != 0:
            score += 0.20

        # Trend contributes 20%
        score += 0.20

        return min(score, 1.0)

    def analyze_symbol(
        self,
        data: Dict[str, pd.DataFrame],
        symbol: str
    ) -> FadeSignal:
        """
        Analyze symbol across all timeframes (multi-timeframe analysis).

        Args:
            data: Dict of {timeframe: DataFrame}
            symbol: Trading symbol

        Returns:
            Combined FadeSignal
        """
        signals = {}

        for timeframe, df in data.items():
            signal = self.analyze_timeframe(df, symbol, timeframe)
            signals[timeframe] = signal

        # Get HTF (higher timeframe) trend
        htf_timeframes = ['M15', 'M5']
        htf_signals = [s for tf, s in signals.items() if tf in htf_timeframes]

        # Consensus: at least 2/3 timeframes agree
        long_count = sum(1 for s in htf_signals if s.signal == Signal.LONG)
        short_count = sum(1 for s in htf_signals if s.signal == Signal.SHORT)

        if long_count >= 2:
            best_signal = max(
                [s for s in htf_signals if s.signal == Signal.LONG],
                key=lambda x: x.confidence
            )
            logger.info(f"{symbol}: LONG consensus ({long_count}/{len(htf_signals)})")
            return best_signal

        elif short_count >= 2:
            best_signal = max(
                [s for s in htf_signals if s.signal == Signal.SHORT],
                key=lambda x: x.confidence
            )
            logger.info(f"{symbol}: SHORT consensus ({short_count}/{len(htf_signals)})")
            return best_signal

        # No consensus
        return FadeSignal(
            signal=Signal.NO_TRADE,
            confidence=0.0,
            timeframe="MULTI",
            symbol=symbol,
            details={
                "reason": "No multi-timeframe consensus",
                "timeframe_signals": {tf: s.signal.value for tf, s in signals.items()}
            }
        )

    def get_liquidity_map(self, data: Dict[str, Dict[str, pd.DataFrame]]) -> dict:
        """
        Build liquidity map across all symbols and timeframes.

        Args:
            data: Nested dict {symbol: {timeframe: DataFrame}}

        Returns:
            Liquidity map with swing levels
        """
        liquidity_map = {}

        for symbol, timeframes in data.items():
            liquidity_map[symbol] = {}

            for timeframe, df in timeframes.items():
                swing_highs = detect_swing_highs(df)
                swing_lows = detect_swing_lows(df)

                # Get recent swing levels
                recent_highs = df[swing_highs == 1]['high'].tail(5).tolist()
                recent_lows = df[swing_lows == 1]['low'].tail(5).tolist()

                liquidity_map[symbol][timeframe] = {
                    'swing_highs': recent_highs,
                    'swing_lows': recent_lows,
                    'last_high': recent_highs[-1] if recent_highs else None,
                    'last_low': recent_lows[-1] if recent_lows else None
                }

        return liquidity_map
