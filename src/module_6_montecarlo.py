"""
Module 6 — Monte Carlo Capital Engine

Simulates equity paths to assess risk of ruin.
"""

import numpy as np
from typing import Dict, Optional
from dataclasses import dataclass
import yaml

from src.utils.logger import setup_logger

logger = setup_logger("CLAWBOT.M6MonteCarlo")


@dataclass
class MonteCarloReport:
    """Monte Carlo simulation results."""
    risk_of_ruin: float           # Probability of reaching $0
    median_return: float           # Median final equity
    percentile_95_drawdown: float  # 95th percentile drawdown
    mean_return: float            # Mean final equity
    percentile_5_return: float    # 5th percentile return
    percentile_95_return: float    # 95th percentile return
    approved: bool                # Whether to proceed (ruin < threshold)
    details: dict


class MonteCarloEngine:
    """Monte Carlo simulation for risk assessment."""

    def __init__(self, config_path: str = "config/config.yaml"):
        """Initialize Monte Carlo engine."""
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        trading = config['trading']
        self.num_paths = trading['monte_carlo_paths']
        self.max_ruin_prob = trading['max_ruin_prob']

        logger.info(
            f"Monte Carlo Engine initialized: "
            f"paths={self.num_paths}, max_ruin={self.max_ruin_prob:.1%}"
        )

    def simulate_equity_paths(
        self,
        initial_capital: float,
        win_rate: float,
        reward_risk_ratio: float,
        risk_per_trade: float,
        num_trades: int = 100
    ) -> np.ndarray:
        """
        Simulate equity paths using Monte Carlo.

        Args:
            initial_capital: Starting capital
            win_rate: Probability of winning
            reward_risk_ratio: Average reward to risk ratio
            risk_per_trade: Risk per trade as fraction of equity
            num_trades: Number of trades to simulate

        Returns:
            Array of final equity values (num_paths,)
        """
        # Simulate each path
        final_equities = np.zeros(self.num_paths)

        for path in range(self.num_paths):
            equity = initial_capital

            for _ in range(num_trades):
                # Check if ruined
                if equity <= 0:
                    break

                # Calculate risk amount
                risk_amount = equity * risk_per_trade

                # Simulate trade outcome
                if np.random.random() < win_rate:
                    # Win
                    reward = risk_amount * reward_risk_ratio
                    equity += reward
                else:
                    # Loss
                    equity -= risk_amount

            final_equities[path] = equity

        return final_equities

    def run_simulation(
        self,
        initial_capital: float,
        win_rate: float,
        reward_risk_ratio: float,
        risk_per_trade: float,
        num_trades: int = 100
    ) -> MonteCarloReport:
        """
        Run full Monte Carlo simulation.

        Args:
            initial_capital: Starting capital
            win_rate: Historical win rate
            reward_risk_ratio: Average reward to risk
            risk_per_trade: Risk per trade as fraction
            num_trades: Trades per simulation

        Returns:
            MonteCarloReport with results
        """
        logger.info(
            f"Running Monte Carlo: capital=${initial_capital:.0f}, "
            f"win_rate={win_rate:.1%}, RR={reward_risk_ratio:.2f}, "
            f"risk={risk_per_trade:.2%}, trades={num_trades}"
        )

        # Run simulation
        final_equities = self.simulate_equity_paths(
            initial_capital=initial_capital,
            win_rate=win_rate,
            reward_risk_ratio=reward_risk_ratio,
            risk_per_trade=risk_per_trade,
            num_trades=num_trades
        )

        # Calculate metrics
        # Risk of ruin (paths that went to <= 10% of initial)
        ruin_threshold = initial_capital * 0.1
        ruin_count = np.sum(final_equities <= ruin_threshold)
        risk_of_ruin = ruin_count / self.num_paths

        # Returns
        returns = (final_equities - initial_capital) / initial_capital

        # Drawdowns (simplified - max peak-to-trough)
        # For simplicity, use deviation from initial
        drawdowns = np.abs(returns)
        percentile_95_drawdown = np.percentile(drawdowns, 95)

        # Return percentiles
        mean_return = np.mean(returns)
        median_return = np.median(returns)
        percentile_5_return = np.percentile(returns, 5)
        percentile_95_return = np.percentile(returns, 95)

        # Approval
        approved = risk_of_ruin < self.max_ruin_prob

        logger.info(
            f"Monte Carlo Results: "
            f"ruin={risk_of_ruin:.2%}, "
            f"median_return={median_return:.2%}, "
            f"95%_dd={percentile_95_drawdown:.2%}, "
            f"approved={approved}"
        )

        return MonteCarloReport(
            risk_of_ruin=risk_of_ruin,
            median_return=median_return,
            percentile_95_drawdown=percentile_95_drawdown,
            mean_return=mean_return,
            percentile_5_return=percentile_5_return,
            percentile_95_return=percentile_95_return,
            approved=approved,
            details={
                'initial_capital': initial_capital,
                'num_paths': self.num_paths,
                'win_rate': win_rate,
                'reward_risk_ratio': reward_risk_ratio,
                'risk_per_trade': risk_per_trade,
                'num_trades': num_trades,
                'final_equities': final_equities.tolist()[:100]  # Sample
            }
        )

    def quick_check(
        self,
        win_rate: float,
        reward_risk_ratio: float,
        risk_per_trade: float
    ) -> bool:
        """
        Quick ruin probability check.

        Args:
            win_rate: Win probability
            reward_risk_ratio: Reward to risk ratio
            risk_per_trade: Risk per trade

        Returns:
            True if approved (low enough ruin risk)
        """
        # Simplified analytical approximation
        # Expected growth per trade
        expected_growth = (win_rate * risk_per_trade * reward_risk_ratio -
                         (1 - win_rate) * risk_per_trade)

        # Variance
        variance = (win_rate * (risk_per_trade * reward_risk_ratio)**2 +
                   (1 - win_rate) * risk_per_trade**2)

        # Expected log growth (for geometric Brownian motion approximation)
        expected_log_growth = expected_growth - 0.5 * variance

        # Quick approximation of ruin probability
        # Using large deviation theory
        if expected_log_growth <= 0:
            # Guaranteed long-term decline
            estimated_ruin = 1.0
        else:
            # Rough approximation
            # P(ruin) ≈ exp(-2 * expected_growth^2 / variance)
            if variance > 0:
                exponent = -2 * expected_growth**2 / variance
                estimated_ruin = min(np.exp(exponent), 1.0)
            else:
                estimated_ruin = 0.0

        approved = estimated_ruin < self.max_ruin_prob

        logger.debug(
            f"Quick MC Check: win={win_rate:.1%}, RR={reward_risk_ratio:.2f}, "
            f"risk={risk_per_trade:.2%}, estimated_ruin={estimated_ruin:.2%}, "
            f"approved={approved}"
        )

        return approved
