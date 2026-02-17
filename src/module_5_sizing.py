"""
Module 5 — Position Sizing

DJ Mode Profit-Ladder Engine.
"""

import numpy as np
from typing import Optional
from dataclasses import dataclass, field
import yaml

from src.utils.logger import setup_logger

logger = setup_logger("CLAWBOT.M5Sizing")


@dataclass
class PositionSize:
    """Position size calculation result."""
    risk_amount: float       # Risk amount in dollars
    dollar_amount: float     # Position size (bet amount)
    reward_risk_ratio: float # Reward to risk ratio
    ladder_level: int        # Current ladder level
    base_balance: float      # Locked profit baseline
    details: dict = field(default_factory=dict)


@dataclass
class LadderState:
    """DJ Mode ladder state."""
    balance: float
    base_balance: float
    ladder_level: int
    wins_in_streak: int = 0


class DJModeSizer:
    """
    DJ Mode Profit-Ladder Engine.

    Ladder formula:
    risk = base_balance × r × (2 ^ ladder_level)

    On Win:
    - profit = risk × RR
    - balance += profit
    - ladder_level += 1
    - If 2 consecutive wins: base_balance = balance, ladder_level = 0 (LOCK)

    On Loss:
    - balance -= risk
    - ladder_level = 0
    - base_balance stays same (locked profits protected)
    """

    def __init__(
        self,
        config_path: str = "config/config.yaml",
        initial_capital: float = 10000
    ):
        """Initialize DJ Mode sizer."""
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        trading = config['trading']

        # DJ Mode parameters
        self.base_risk = 0.05  # 5% base risk
        self.reward_risk_ratio = 5  # 1:5 reward
        self.wins_to_lock = 2  # Consecutive wins to lock profits

        # State
        self.state = LadderState(
            balance=initial_capital,
            base_balance=initial_capital,
            ladder_level=0,
            wins_in_streak=0
        )

        logger.info(
            f"DJ Mode initialized: risk={self.base_risk:.1%}, "
            f"RR={self.reward_risk_ratio}:1, wins_to_lock={self.wins_to_lock}"
        )

    def get_risk(self) -> float:
        """Calculate risk based on ladder level."""
        return self.state.base_balance * self.base_risk * (2 ** self.state.ladder_level)

    def calculate_position(self) -> PositionSize:
        """
        Calculate position size using DJ Mode ladder.

        Returns:
            PositionSize with risk, reward, and ladder state
        """
        risk = self.get_risk()
        reward = risk * self.reward_risk_ratio

        logger.info(
            f"DJ Mode: balance=${self.state.balance:.2f}, "
            f"base=${self.state.base_balance:.2f}, "
            f"level={self.state.ladder_level}, "
            f"risk=${risk:.2f}, reward=${reward:.2f}"
        )

        return PositionSize(
            risk_amount=risk,
            dollar_amount=risk,  # For binary bet, risk = position
            reward_risk_ratio=self.reward_risk_ratio,
            ladder_level=self.state.ladder_level,
            base_balance=self.state.base_balance,
            details={
                'balance': self.state.balance,
                'base_balance': self.state.base_balance,
                'ladder_level': self.state.ladder_level,
                'wins_in_streak': self.state.wins_in_streak,
                'risk': risk,
                'reward': reward
            }
        )

    def record_win(self) -> dict:
        """
        Record a winning trade.

        Returns:
            Trade result details
        """
        risk = self.get_risk()
        profit = risk * self.reward_risk_ratio

        self.state.balance += profit
        self.state.ladder_level += 1
        self.state.wins_in_streak += 1

        # Check for lock (2 consecutive wins)
        locked = False
        if self.state.wins_in_streak >= self.wins_to_lock:
            self.state.base_balance = self.state.balance
            self.state.ladder_level = 0
            self.state.wins_in_streak = 0
            locked = True

        logger.info(
            f"WIN: +${profit:.2f}, balance=${self.state.balance:.2f}, "
            f"locked={locked}, new_base=${self.state.base_balance:.2f}"
        )

        return {
            'outcome': 'win',
            'profit': profit,
            'new_balance': self.state.balance,
            'new_base_balance': self.state.base_balance,
            'ladder_level': self.state.ladder_level,
            'locked': locked
        }

    def record_loss(self) -> dict:
        """
        Record a losing trade.

        Returns:
            Trade result details
        """
        risk = self.get_risk()

        self.state.balance -= risk
        self.state.ladder_level = 0
        self.state.wins_in_streak = 0

        # base_balance stays the same (locked profits protected)

        logger.info(
            f"LOSS: -${risk:.2f}, balance=${self.state.balance:.2f}, "
            f"base_balance preserved=${self.state.base_balance:.2f}"
        )

        return {
            'outcome': 'loss',
            'loss': risk,
            'new_balance': self.state.balance,
            'base_balance': self.state.base_balance,
            'ladder_level': self.state.ladder_level
        }

    def get_state(self) -> dict:
        """Get current ladder state."""
        return {
            'balance': self.state.balance,
            'base_balance': self.state.base_balance,
            'ladder_level': self.state.ladder_level,
            'wins_in_streak': self.state.wins_in_streak,
            'risk': self.get_risk(),
            'profit_locked': self.state.balance - self.state.base_balance
        }

    def reset(self, capital: float = None):
        """Reset ladder state."""
        if capital:
            self.state.balance = capital
            self.state.base_balance = capital
        else:
            self.state.balance = self.state.base_balance

        self.state.ladder_level = 0
        self.state.wins_in_streak = 0

        logger.info(f"Ladder reset: balance=${self.state.balance:.2f}")


# Backward compatibility alias
KellySizer = DJModeSizer
