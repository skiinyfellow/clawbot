"""
Module 5 — Position Sizing

DJ Mode with Vault System.
Kelly Betting + Single Double.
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
    is_double: bool         # Whether this is a double (after win)
    base_balance: float     # Locked profit baseline
    vault_balance: float    # Protected vault balance
    details: dict = field(default_factory=dict)


@dataclass
class DJState:
    """DJ Mode state with Vault."""
    balance: float          # Trading balance
    base_balance: float    # Starting balance (for risk calc)
    vault: float           # Vault balance (protected)
    after_win: bool = False  # True if next trade is doubled


class DJModeSizer:
    """
    DJ Mode with Vault System.

    DYNAMIC KELLY BETTING + SINGLE DOUBLE:

    1. Calculate Kelly based on win rate and reward:risk ratio
    2. Apply fractional Kelly (25%)
    3. Clamp between min (1%) and max (5%) risk
    4. After WIN: Double to 10% for ONE trade
    5. After that trade: Back to base Kelly

    VAULT:
    - 25% of profits → Vault (protected)
    - 75% of profits → Trading balance
    - Vault is NEVER used for trading
    - Only for: payout or refill after wipeout
    """

    def __init__(
        self,
        config_path: str = "config/config.yaml",
        initial_capital: float = 10000,
        win_rate: float = 0.60  # Default 60% win rate
    ):
        """Initialize DJ Mode sizer."""
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        self.reward_risk_ratio = config.get('trading', {}).get('dj_mode', {}).get('reward_risk_ratio', 5)
        self.kelly_fraction = config.get('trading', {}).get('kelly_fraction', 0.25)
        self.min_risk = config.get('trading', {}).get('min_risk', 0.01)
        self.max_risk = config.get('trading', {}).get('max_risk', 0.05)

        self.win_rate = win_rate

        self.state = DJState(
            balance=initial_capital,
            base_balance=initial_capital,
            vault=0.0,
            after_win=False
        )

        # Calculate base Kelly for logging
        base_kelly = self._calculate_kelly(self.win_rate)
        logger.info(
            f"DJ Mode initialized: base=${initial_capital}, "
            f"RR={self.reward_risk_ratio}:1, Kelly={base_kelly:.1%} (win_rate={self.win_rate:.0%}), "
            f"double=10%, vault=25%"
        )

    def _calculate_kelly(self, win_rate: float = None) -> float:
        """
        Calculate Kelly percentage using Kelly Criterion.

        Kelly formula: f* = (bp - q) / b
        Where:
        - b = reward:risk ratio
        - p = win rate
        - q = 1 - p (loss rate)

        Returns fractional Kelly (b * p - q) / b * kelly_fraction
        """
        if win_rate is None:
            win_rate = self.win_rate

        p = win_rate
        q = 1 - p
        b = self.reward_risk_ratio

        # Full Kelly
        kelly = (b * p - q) / b

        # Apply fractional Kelly
        fractional_kelly = kelly * self.kelly_fraction

        # Clamp between min and max
        clamped_kelly = max(self.min_risk, min(self.max_risk, fractional_kelly))

        return clamped_kelly

    def get_risk_pct(self) -> float:
        """Get current risk percentage."""
        if self.state.after_win:
            return 0.10  # 10% after win (double)
        # Dynamic Kelly based on win rate
        return self._calculate_kelly()

    def get_risk(self) -> float:
        """Calculate risk amount."""
        risk_pct = self.get_risk_pct()
        return self.state.base_balance * risk_pct

    def calculate_position(self) -> PositionSize:
        """Calculate position size using dynamic Kelly."""
        risk_pct = self.get_risk_pct()
        risk = self.state.base_balance * risk_pct
        reward = risk * self.reward_risk_ratio

        logger.info(
            f"DJ Mode: balance=${self.state.balance:.2f}, "
            f"vault=${self.state.vault:.2f}, "
            f"double={self.state.after_win} ({risk_pct:.1%}), "
            f"risk=${risk:.2f}, reward=${reward:.2f}, win_rate={self.win_rate:.0%}"
        )

        return PositionSize(
            risk_amount=risk,
            dollar_amount=risk,
            reward_risk_ratio=self.reward_risk_ratio,
            is_double=self.state.after_win,
            base_balance=self.state.base_balance,
            vault_balance=self.state.vault,
            details={
                'balance': self.state.balance,
                'base_balance': self.state.base_balance,
                'vault': self.state.vault,
                'after_win': self.state.after_win,
                'risk_pct': risk_pct,
                'risk': risk,
                'reward': reward,
                'win_rate': self.win_rate,
                'kelly': self._calculate_kelly()
            }
        )

    def record_win(self) -> dict:
        """
        Record a winning trade.

        - 25% of profit → Vault
        - 75% of profit → Trading balance
        - If this was a double trade: reset to base Kelly
        - If normal trade: set flag for double (10%)
        """
        risk = self.get_risk()
        profit = risk * self.reward_risk_ratio

        # Split profit: 25% to vault, 75% to balance (from config)
        vault_pct = 0.25
        vault_amount = profit * vault_pct
        balance_profit = profit - vault_amount

        self.state.vault += vault_amount
        self.state.balance += balance_profit

        # Update base if profitable
        if self.state.balance > self.state.base_balance:
            self.state.base_balance = self.state.balance

        # If this was a double trade, reset. Otherwise, set for double.
        if self.state.after_win:
            self.state.after_win = False  # Reset after double trade
        else:
            self.state.after_win = True   # Next trade is doubled

        logger.info(
            f"WIN: +${profit:.2f} (vault=${vault_amount:.2f}, balance=+${balance_profit:.2f}), "
            f"double_next={self.state.after_win}, vault_total=${self.state.vault:.2f}"
        )

        return {
            'outcome': 'win',
            'profit': profit,
            'vault_amount': vault_amount,
            'balance_profit': balance_profit,
            'new_balance': self.state.balance,
            'new_vault': self.state.vault,
            'after_win': self.state.after_win,
            'win_rate': self.win_rate
        }

    def record_loss(self) -> dict:
        """
        Record a losing trade.

        - Lose risk amount from balance
        - Reset to base Kelly
        - Vault stays protected
        """
        risk = self.get_risk()

        self.state.balance -= risk

        # Reset after_win flag (back to base Kelly)
        self.state.after_win = False

        logger.info(
            f"LOSS: -${risk:.2f}, balance=${self.state.balance:.2f}, "
            f"vault preserved=${self.state.vault:.2f}, risk back to {self.get_risk_pct():.1%}"
        )

        return {
            'outcome': 'loss',
            'loss': risk,
            'new_balance': self.state.balance,
            'vault': self.state.vault,
            'after_win': self.state.after_win,
            'win_rate': self.win_rate
        }

    def get_state(self) -> dict:
        """Get current state."""
        return {
            'balance': self.state.balance,
            'base_balance': self.state.base_balance,
            'vault': self.state.vault,
            'risk_pct': self.get_risk_pct(),
            'risk': self.get_risk(),
            'total_equity': self.state.balance + self.state.vault,
            'is_double': self.state.after_win,
            'win_rate': self.win_rate,
            'kelly': self._calculate_kelly()
        }

    def set_win_rate(self, win_rate: float):
        """Update win rate and recalculate Kelly."""
        self.win_rate = max(0.0, min(1.0, win_rate))
        new_kelly = self._calculate_kelly()
        logger.info(f"Win rate updated to {self.win_rate:.0%}, Kelly now {new_kelly:.1%}")

    def can_continue(self) -> bool:
        """Check if trading can continue."""
        return self.state.balance > 0

    def refill_from_vault(self) -> bool:
        """Refill trading balance from vault after wipeout."""
        if self.state.vault <= 0:
            return False

        needed = self.state.base_balance - self.state.balance
        if needed <= 0:
            return False

        refill = min(needed, self.state.vault)
        self.state.balance += refill
        self.state.vault -= refill

        logger.info(f"REFILL: +${refill:.2f} from vault, balance=${self.state.balance:.2f}")
        return True

    def reset(self, capital: float = None):
        """Reset state."""
        if capital:
            self.state.balance = capital
            self.state.base_balance = capital

        self.state.after_win = False

        logger.info(f"DJ Mode reset: balance=${self.state.balance:.2f}, vault=${self.state.vault:.2f}")


# Backward compatibility alias
KellySizer = DJModeSizer
