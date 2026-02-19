"""
CLAWBOT Engine 5: LFG (Liquidity + FVG + HTF)
==============================================
Structural liquidity sweep detection for 5-minute Polymarket contracts.

Key Concept:
- NOT statistical probability trading
- Structural priming increases sweep probability
- When liquidity pool exists + compression + FVG + HTF bias = true probability 30-50%

Markets: NASDAQ-100, Bitcoin
Timeframe: 5-minute contracts
"""

import time
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
import math


@dataclass
class LiquidityPool:
    """Represents a liquidity pool (equal highs/lows)."""
    level: float
    type: str  # 'high' or 'low'
    strength: float  # 0-1 based on touch count
    distance_pct: float  # % away from current price
    age: int  # bars since formed


@dataclass
class FVG:
    """Fair Value Gap."""
    high: float
    low: float
    direction: str  # 'bullish' or 'bearish'
    strength: float
    bars_ago: int


@dataclass
class Compression:
    """Price compression zone."""
    high: float
    low: float
    bars: int
    tightening_rate: float  # how fast range is shrinking


@dataclass
class SweepSignal:
    """Complete sweep signal."""
    market: str  # 'nas100' or 'btc'
    direction: str  # 'long' or 'short'
    confidence: float  # 0-100%
    price_target: float
    current_price: float
    liquidity_pool: LiquidityPool
    components: Dict[str, bool] = field(default_factory=dict)
    edge_over_market: float = 0.0  # true_prob - market_prob
    timestamp: float = field(default_factory=time.time)


class LFGStrategy:
    """
    LFG (Liquidity + FVG + HTF) Strategy for 5-minute Polymarket contracts.

    Signal Logic:
    1. Detect liquidity pools (equal highs/lows)
    2. Detect compression (tightening range)
    3. Detect FVG stacking
    4. Check HTF bias alignment
    5. Check recent displacement
    6. Calculate true probability vs market probability
    """

    def __init__(self, config: dict):
        self.config = config.get('lfg', {})

        # Contract settings
        self.markets = self.config.get('markets', ['nas100', 'btc'])
        self.timeframe = self.config.get('timeframe', '5m')

        # Liquidity detection
        self.lookback_bars = self.config.get('lookback_bars', 50)
        self.tolerance = self.config.get('tolerance', 0.001)  # 0.1% for equal levels
        self.max_pool_distance = self.config.get('max_pool_distance', 0.02)  # 2%

        # Compression settings
        self.compression_bars = self.config.get('compression_bars', 5)
        self.compression_threshold = self.config.get('compression_threshold', 0.003)  # 0.3%

        # FVG settings
        self.fvg_lookback = self.config.get('fvg_lookback', 10)
        self.min_fvg_size = self.config.get('min_fvg_size', 0.001)  # 0.1%

        # HTF bias
        self.htf_timeframe = self.config.get('htf_timeframe', '15m')

        # Confidence scoring
        self.min_confidence = self.config.get('min_confidence', 25)  # minimum 25%

        # DJ Mode integration
        self.use_kelly = self.config.get('use_kelly', True)
        self.kelly_fraction = self.config.get('kelly_fraction', 0.25)

        # Vault settings
        self.vault_pct = self.config.get('vault_percentage', 0.25)

        # State
        self.active_signals: Dict[str, SweepSignal] = {}
        self.signal_history: List[SweepSignal] = []
        self.total_trades = 0
        self.wins = 0

    # =========================================================================
    # LIQUIDITY DETECTION
    # =========================================================================

    def find_equal_highs(self, highs: List[float], tolerance: float = None) -> List[LiquidityPool]:
        """Find equal highs (liquidity pools)."""
        if tolerance is None:
            tolerance = self.tolerance

        pools = []
        for i in range(len(highs) - 2):
            current = highs[i]
            # Check if this high matches any within tolerance
            matches = 1
            for j in range(i + 1, len(highs)):
                if abs(highs[j] - current) / current < tolerance:
                    matches += 1

            if matches >= 2:  # At least 2 equal highs
                strength = min(matches / 5, 1.0)  # Cap at 5 touches
                distance_pct = (current - highs[-1]) / highs[-1]

                if 0 < distance_pct < self.max_pool_distance:  # Above current price
                    pools.append(LiquidityPool(
                        level=current,
                        type='high',
                        strength=strength,
                        distance_pct=distance_pct,
                        age=len(highs) - i
                    ))

        # Sort by strength
        pools.sort(key=lambda x: x.strength, reverse=True)
        return pools

    def find_equal_lows(self, lows: List[float], tolerance: float = None) -> List[LiquidityPool]:
        """Find equal lows (liquidity pools)."""
        if tolerance is None:
            tolerance = self.tolerance

        pools = []
        for i in range(len(lows) - 2):
            current = lows[i]
            matches = 1
            for j in range(i + 1, len(lows)):
                if abs(lows[j] - current) / current < tolerance:
                    matches += 1

            if matches >= 2:
                strength = min(matches / 5, 1.0)
                distance_pct = (lows[-1] - current) / lows[-1]

                if 0 < distance_pct < self.max_pool_distance:  # Below current price
                    pools.append(LiquidityPool(
                        level=current,
                        type='low',
                        strength=strength,
                        distance_pct=distance_pct,
                        age=len(lows) - i
                    ))

        pools.sort(key=lambda x: x.strength, reverse=True)
        return pools

    # =========================================================================
    # COMPRESSION DETECTION
    # =========================================================================

    def detect_compression(self, highs: List[float], lows: List[float]) -> Optional[Compression]:
        """Detect price compression (tightening range)."""
        if len(highs) < self.compression_bars:
            return None

        recent_highs = highs[-self.compression_bars:]
        recent_lows = lows[-self.compression_bars:]

        ranges = [h - l for h, l in zip(recent_highs, recent_lows)]

        # Check if range is shrinking
        if len(ranges) < 3:
            return None

        avg_early = sum(ranges[:2]) / 2
        avg_late = sum(ranges[-2:]) / 2

        tightening = (avg_early - avg_late) / avg_early

        if tightening > self.compression_threshold:
            return Compression(
                high=max(recent_highs),
                low=min(recent_lows),
                bars=self.compression_bars,
                tightening_rate=tightening
            )

        return None

    # =========================================================================
    # FVG DETECTION
    # =========================================================================

    def find_fvgs(self, highs: List[float], lows: List[float], closes: List[float]) -> List[FVG]:
        """Find Fair Value Gaps."""
        fvgs = []

        for i in range(2, len(highs)):
            # Bullish FVG: low of candle i > high of candle i-2
            bullish_gap = lows[i] - highs[i-2]
            if bullish_gap > self.min_fvg_size:
                size_pct = bullish_gap / closes[i]
                fvgs.append(FVG(
                    high=highs[i-2],
                    low=lows[i],
                    direction='bullish',
                    strength=min(size_pct / 0.01, 1.0),  # Normalize to 1%
                    bars_ago=len(highs) - i
                ))

            # Bearish FVG: high of candle i < low of candle i-2
            bearish_gap = lows[i-2] - highs[i]
            if bearish_gap > self.min_fvg_size:
                size_pct = bearish_gap / closes[i]
                fvgs.append(FVG(
                    high=highs[i],
                    low=lows[i-2],
                    direction='bearish',
                    strength=min(size_pct / 0.01, 1.0),
                    bars_ago=len(highs) - i
                ))

        return fvgs

    def detect_fvg_stack(self, fvgs: List[FVG], direction: str) -> float:
        """Detect FVG stacking (multiple FVGs in same direction)."""
        if not fvgs:
            return 0.0

        same_direction = [f for f in fvgs if f.direction == direction]

        if len(same_direction) >= 3:
            return 1.0
        elif len(same_direction) == 2:
            return 0.7
        elif len(same_direction) == 1:
            return 0.3

        return 0.0

    # =========================================================================
    # HTF BIAS & DISPLACEMENT
    # =========================================================================

    def get_htf_bias(self, htf_closes: List[float], htf_opens: List[float]) -> str:
        """Determine higher timeframe bias."""
        if len(htf_closes) < 2:
            return 'neutral'

        recent_trend = htf_closes[-1] - htf_closes[-2]
        prior_trend = htf_closes[-2] - htf_closes[-3] if len(htf_closes) > 2 else 0

        if recent_trend > 0 and prior_trend >= 0:
            return 'bullish'
        elif recent_trend < 0 and prior_trend <= 0:
            return 'bearish'

        return 'neutral'

    def detect_displacement(self, highs: List[float], lows: List[float], closes: List[float]) -> bool:
        """Check if displacement candle printed recently."""
        if len(closes) < 3:
            return False

        # Displacement: large candle breaking structure
        for i in range(-3, 0):
            candle_range = abs(highs[i] - lows[i])
            avg_range = sum(abs(h - l) for h, l in zip(highs[-10:-3], lows[-10:-3])) / 7

            if candle_range > avg_range * 2:  # 2x average
                return True

        return False

    # =========================================================================
    # SIGNAL GENERATION
    # =========================================================================

    def calculate_confidence(
        self,
        liquidity_pool: Optional[LiquidityPool],
        compression: Optional[Compression],
        fvg_stack: float,
        htf_bias: str,
        displacement: bool,
        direction: str
    ) -> float:
        """Calculate signal confidence (0-100%)."""
        confidence = 0.0

        # Liquidity pool (30%)
        if liquidity_pool:
            confidence += 30 * liquidity_pool.strength

        # Compression (20%)
        if compression:
            confidence += 20 * min(compression.tightening_rate / 0.01, 1.0)

        # FVG stacking (20%)
        confidence += 20 * fvg_stack

        # HTF bias (20%)
        if htf_bias == direction:
            confidence += 20
        elif htf_bias == 'neutral':
            confidence += 10

        # Displacement (10%)
        if displacement:
            confidence += 10

        return min(confidence, 100.0)

    def calculate_edge(self, confidence: float, market_price: float) -> float:
        """
        Calculate edge over market probability.
        confidence = our true probability estimate
        market_price = market's probability (e.g., 0.20)

        Edge = true_prob - market_prob
        """
        true_prob = confidence / 100.0
        market_prob = market_price

        return true_prob - market_prob

    def analyze_market(
        self,
        market: str,
        current_price: float,
        highs: List[float],
        lows: List[float],
        closes: List[float],
        htf_closes: List[float],
        htf_opens: List[float],
        market_price: float  # Polymarket contract price
    ) -> Optional[SweepSignal]:
        """Analyze market and generate signal if edge exists."""

        # 1. Find liquidity pools
        equal_highs = self.find_equal_highs(highs)
        equal_lows = self.find_equal_lows(lows)

        # 2. Detect compression
        compression = self.detect_compression(highs, lows)

        # 3. Find FVGs
        fvgs = self.find_fvgs(highs, lows, closes)

        # 4. Get HTF bias
        htf_bias = self.get_htf_bias(htf_closes, htf_opens)

        # 5. Check displacement
        displacement = self.detect_displacement(highs, lows, closes)

        # 6. Determine direction and build signals
        signals = []

        # Long signal: equal lows below + bullish FVG + HTF bullish
        if equal_lows:
            fvg_stack = self.detect_fvg_stack(fvgs, 'bullish')
            confidence = self.calculate_confidence(
                equal_lows[0] if equal_lows else None,
                compression,
                fvg_stack,
                htf_bias,
                displacement,
                'long'
            )

            if confidence >= self.min_confidence:
                edge = self.calculate_edge(confidence, market_price)

                signals.append(SweepSignal(
                    market=market,
                    direction='long',
                    confidence=confidence,
                    price_target=equal_lows[0].level,
                    current_price=current_price,
                    liquidity_pool=equal_lows[0],
                    components={
                        'liquidity_pool': bool(equal_lows),
                        'compression': bool(compression),
                        'fvg_stack': fvg_stack > 0.5,
                        'htf_bullish': htf_bias == 'bullish',
                        'displacement': displacement
                    },
                    edge_over_market=edge
                ))

        # Short signal: equal highs above + bearish FVG + HTF bearish
        if equal_highs:
            fvg_stack = self.detect_fvg_stack(fvgs, 'bearish')
            confidence = self.calculate_confidence(
                equal_highs[0] if equal_highs else None,
                compression,
                fvg_stack,
                htf_bias,
                displacement,
                'short'
            )

            if confidence >= self.min_confidence:
                edge = self.calculate_edge(confidence, market_price)

                signals.append(SweepSignal(
                    market=market,
                    direction='short',
                    confidence=confidence,
                    price_target=equal_highs[0].level,
                    current_price=current_price,
                    liquidity_pool=equal_highs[0],
                    components={
                        'liquidity_pool': bool(equal_highs),
                        'compression': bool(compression),
                        'fvg_stack': fvg_stack > 0.5,
                        'htf_bearish': htf_bias == 'bearish',
                        'displacement': displacement
                    },
                    edge_over_market=edge
                ))

        # Return best signal (highest confidence with positive edge)
        if signals:
            # Filter for positive edge
            valid_signals = [s for s in signals if s.edge_over_market > 0]
            if valid_signals:
                valid_signals.sort(key=lambda x: x.confidence, reverse=True)
                return valid_signals[0]

        return None

    # =========================================================================
    # POSITION SIZING (DJ MODE INTEGRATION)
    # =========================================================================

    def calculate_position_size(
        self,
        confidence: float,
        capital: float,
        entry_price: float,
        stop_price: float
    ) -> float:
        """Calculate position size using Kelly Criterion."""
        if not self.use_kelly:
            return capital * 0.05  # Fixed 5%

        # Win rate based on confidence
        win_rate = confidence / 100.0

        # Kelly formula: f* = (bp - q) / b
        # b = reward/risk ratio (assume 1:1 for sweeps)
        b = 1.0
        q = 1 - win_rate

        kelly = (b * win_rate - q) / b

        # Apply fractional Kelly
        kelly *= self.kelly_fraction

        # Clamp between 1-5%
        kelly = max(0.01, min(kelly, 0.05))

        return capital * kelly

    def calculate_risk_reward(
        self,
        entry: float,
        target: float,
        stop: float
    ) -> Tuple[float, float]:
        """Calculate risk/reward ratio."""
        risk = abs(entry - stop)
        reward = abs(target - entry)

        if risk == 0:
            return 0.0, 0.0

        rr = reward / risk
        risk_pct = risk / entry

        return rr, risk_pct

    # =========================================================================
    # STATS & REPORTING
    # =========================================================================

    def record_trade(self, won: bool):
        """Record trade result."""
        self.total_trades += 1
        if won:
            self.wins += 1

    def get_win_rate(self) -> float:
        """Calculate win rate."""
        if self.total_trades == 0:
            return 0.0
        return (self.wins / self.total_trades) * 100

    def get_stats(self) -> dict:
        """Return strategy statistics."""
        return {
            'total_trades': self.total_trades,
            'wins': self.wins,
            'win_rate': self.get_win_rate(),
            'active_signals': len(self.active_signals),
            'markets': self.markets,
            'min_confidence': self.min_confidence
        }

    def get_signal_summary(self, signal: SweepSignal) -> str:
        """Generate human-readable signal summary."""
        components = []
        if signal.components.get('liquidity_pool'):
            pool_type = signal.liquidity_pool.type.upper()
            components.append(f"{pool_type} @ {signal.liquidity_pool.level:.2f}")
        if signal.components.get('compression'):
            components.append("COMPRESSION")
        if signal.components.get('fvg_stack'):
            components.append("FVG STACK")
        if signal.components.get('htf_bullish'):
            components.append("HTF BULLISH")
        if signal.components.get('htf_bearish'):
            components.append("HTF BEARISH")
        if signal.components.get('displacement'):
            components.append("DISPLACEMENT")

        return f"{signal.direction.upper()} | {signal.confidence:.0f}% CONF | {' | '.join(components)}"
