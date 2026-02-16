"""
Module 5 — Position Sizing

Kelly Criterion position sizing.
"""

import numpy as np
from typing import Optional
from dataclasses import dataclass
import yaml

from src.utils.logger import setup_logger

logger = setup_logger("CLAWBOT.M5Sizing")


@dataclass
class PositionSize:
    """Position size calculation result."""
    kelly_fraction: float      # Raw Kelly fraction
    adjusted_fraction: float   # Fractional Kelly (clamped)
    dollar_amount: float       # Position size in dollars
    risk_amount: float         # Risk amount in dollars
    confidence: float          # Confidence multiplier


class KellySizer:
    """Kelly Criterion position sizing."""

    def __init__(self, config_path: str = "config/config.yaml"):
        """Initialize Kelly sizer with config."""
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        trading = config['trading']
        self.kelly_fraction = trading['kelly_fraction']
        self.min_risk = trading['min_risk']
        self.max_risk = trading['max_risk']

        logger.info(
            f"Kelly Sizer initialized: fraction={self.kelly_fraction}, "
            f"risk_range=[{self.min_risk:.1%}, {self.max_risk:.1%}]"
        )

    def calculate_kelly(
        self,
        win_rate: float,
        reward_risk_ratio: float
    ) -> float:
        """
        Calculate Kelly fraction.

        Formula:
        f* = (bp - q) / b

        Where:
        - b = odds received (reward/risk ratio)
        - p = probability of win
        - q = probability of loss (1-p)

        Args:
            win_rate: Probability of winning (0 to 1)
            reward_risk_ratio: Reward to risk ratio (b)

        Returns:
            Kelly fraction (can be negative or > 1)
        """
        if reward_risk_ratio <= 0:
            return 0.0

        p = win_rate
        q = 1 - p
        b = reward_risk_ratio

        # Kelly formula
        kelly = (b * p - q) / b

        return float(kelly)

    def calculate_position_size(
        self,
        win_rate: float,
        reward_risk_ratio: float,
        capital: float,
        confidence: float = 1.0
    ) -> PositionSize:
        """
        Calculate position size using Kelly Criterion.

        Args:
            win_rate: Historical win rate (0 to 1)
            reward_risk_ratio: Average reward to risk ratio
            capital: Total trading capital
            confidence: Signal confidence (0 to 1), multiplies position

        Returns:
            PositionSize with all details
        """
        # Calculate raw Kelly
        raw_kelly = self.calculate_kelly(win_rate, reward_risk_ratio)

        # Apply fractional Kelly
        fractional_kelly = raw_kelly * self.kelly_fraction

        # Adjust for confidence
        adjusted_kelly = fractional_kelly * confidence

        # Clamp to risk bounds
        clamped_kelly = np.clip(adjusted_kelly, self.min_risk, self.max_risk)

        # Calculate dollar amounts
        risk_amount = capital * clamped_kelly

        # Position size = risk / (1 - win_rate) for symmetric
        # But for binary outcomes on Polymarket:
        # Position size is the bet amount directly

        dollar_amount = capital * clamped_kelly

        logger.info(
            f"Position Sizing: win_rate={win_rate:.1%}, "
            f"RR={reward_risk_ratio:.2f}, raw_kelly={raw_kelly:.2%}, "
            f"fractional={fractional_kelly:.2%}, "
            f"clamped={clamped_kelly:.2%}, amount=${dollar_amount:.2f}"
        )

        return PositionSize(
            kelly_fraction=raw_kelly,
            adjusted_fraction=clamped_kelly,
            dollar_amount=dollar_amount,
            risk_amount=risk_amount,
            confidence=confidence
        )

    def estimate_win_rate(
        self,
        recent_trades: list,
        default: float = 0.55
    ) -> float:
        """
        Estimate win rate from recent trades.

        Args:
            recent_trades: List of trade results (True=win, False=loss)
            default: Default win rate if no trades

        Returns:
            Estimated win rate
        """
        if not recent_trades:
            logger.debug(f"No trades yet, using default win rate: {default:.1%}")
            return default

        wins = sum(1 for t in recent_trades if t)
        win_rate = wins / len(recent_trades)

        # Apply Bayesian shrinkage toward default
        n = len(recent_trades)
        shrinkage = n / (n + 10)  # More trades = less shrinkage
        adjusted_rate = (win_rate * shrinkage) + (default * (1 - shrinkage))

        logger.debug(
            f"Win rate: raw={win_rate:.1%}, "
            f"adjusted={adjusted_rate:.1%} (n={n})"
        )

        return adjusted_rate

    def estimate_reward_risk(
        self,
        recent_trades: list,
        default: float = 1.5
    ) -> float:
        """
        Estimate reward-to-risk ratio from recent trades.

        Args:
            recent_trades: List of (win_amount, loss_amount) tuples
            default: Default RR if no trades

        Returns:
            Estimated RR ratio
        """
        if not recent_trades:
            logger.debug(f"No trades yet, using default RR: {default:.2f}")
            return default

        wins = [t[0] for t in recent_trades if t[0] > 0]
        losses = [abs(t[1]) for t in recent_trades if t[1] < 0]

        if not wins or not losses:
            return default

        avg_win = sum(wins) / len(wins)
        avg_loss = sum(losses) / len(losses)

        rr = avg_win / avg_loss if avg_loss > 0 else default

        logger.debug(f"Reward/Risk: {rr:.2f} (avg_win=${avg_win:.2f}, avg_loss=${avg_loss:.2f})")

        return rr

    def calculate_optimal_fraction(
        self,
        win_rate: float,
        reward_risk_ratio: float
    ) -> float:
        """
        Calculate optimal fraction using Edge/Risk approach.

        This is a simpler approach when exact Kelly is risky.

        Args:
            win_rate: Win probability
            reward_risk_ratio: Average RR

        Returns:
            Optimal fraction to risk
        """
        # Expected value
        expected_value = (win_rate * reward_risk_ratio) - (1 - win_rate)

        if expected_value <= 0:
            return 0.0

        # Scale by edge size
        edge_factor = min(expected_value * 5, 1.0)  # Cap at 1x

        return float(edge_factor * self.kelly_fraction)
