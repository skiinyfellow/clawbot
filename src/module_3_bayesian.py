"""
Module 3 — Bayesian Price Engine

Computes posterior probability from multi-source data.
"""

import pandas as pd
import numpy as np
from typing import Dict, Optional
from dataclasses import dataclass
import yaml

from src.utils.logger import setup_logger
from src.utils.indicators import calculate_momentum, calculate_volatility, Trend, detect_trend

logger = setup_logger("CLAWBOT.M3Bayesian")


@dataclass
class BayesianEdge:
    """Bayesian probability edge."""
    posterior: float          # P_posterior from our model
    implied: float            # P0 from Polymarket
    edge: float               # EDGE = posterior - implied
    approved: bool            # Whether edge >= threshold
    details: dict


class BayesianPriceEngine:
    """Computes Bayesian probability from multi-source data."""

    def __init__(self, config_path: str = "config/config.yaml"):
        """Initialize Bayesian engine with config."""
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        self.min_edge = config['trading']['min_edge']
        logger.info(f"Bayesian Price Engine initialized (min edge: {self.min_edge:.1%})")

    def compute_posterior(
        self,
        btc_momentum: float,
        btc_volatility: float,
        nas_momentum: float,
        nas_volatility: float,
        correlation: float,
        convergence: float = 0.5
    ) -> float:
        """
        Compute posterior probability.

        Formula:
        P_posterior ∝ momentum × volatility × correlation × convergence

        Args:
            btc_momentum: BTC momentum (-1 to 1)
            btc_volatility: BTC volatility (0 to 1)
            nas_momentum: NAS100 momentum (-1 to 1)
            nas_volatility: NAS100 volatility (0 to 1)
            correlation: Cross-symbol correlation (-1 to 1)
            convergence: Cross-exchange convergence (0 to 1)

        Returns:
            Posterior probability (0 to 1)
        """
        # Average momentum (normalized to 0-1)
        avg_momentum = (btc_momentum + nas_momentum) / 2
        momentum_factor = (avg_momentum + 1) / 2  # Convert -1:1 to 0:1

        # Average volatility
        avg_volatility = (btc_volatility + nas_volatility) / 2

        # Correlation factor (stronger correlation = more confidence)
        correlation_factor = abs(correlation)

        # Convergence factor
        convergence_factor = convergence

        # Posterior calculation
        posterior = (
            momentum_factor *
            (0.5 + avg_volatility * 0.5) *
            (0.5 + correlation_factor * 0.5) *
            convergence_factor
        )

        return float(np.clip(posterior, 0.0, 1.0))

    def compute_edge(
        self,
        posterior: float,
        implied: float
    ) -> float:
        """
        Compute edge between posterior and implied.

        Args:
            posterior: Our computed posterior probability
            implied: Polymarket implied probability

        Returns:
            Edge value (can be negative)
        """
        return posterior - implied

    def analyze_market(
        self,
        btc_data: pd.DataFrame,
        nas_data: pd.DataFrame,
        correlation: float,
        polymarket_implied: float
    ) -> BayesianEdge:
        """
        Complete market analysis for probability edge.

        Args:
            btc_data: BTCUSD OHLCV DataFrame
            nas_data: NAS100 OHLCV DataFrame
            correlation: BTC-NAS correlation
            polymarket_implied: Polymarket implied probability

        Returns:
            BayesianEdge with all details
        """
        # Calculate momentum and volatility for each
        btc_momentum = calculate_momentum(btc_data)
        btc_volatility = calculate_volatility(btc_data)
        nas_momentum = calculate_momentum(nas_data)
        nas_volatility = calculate_volatility(nas_data)

        # Calculate trend alignment
        btc_trend = detect_trend(btc_data)
        nas_trend = detect_trend(nas_data)

        # Convergence: both trends aligned
        if btc_trend == nas_trend:
            if btc_trend == Trend.BULLISH:
                convergence = 0.8
            elif btc_trend == Trend.BEARISH:
                convergence = 0.8
            else:
                convergence = 0.5
        else:
            convergence = 0.3  # Divergent trends

        # Compute posterior
        posterior = self.compute_posterior(
            btc_momentum=btc_momentum,
            btc_volatility=btc_volatility,
            nas_momentum=nas_momentum,
            nas_volatility=nas_volatility,
            correlation=correlation,
            convergence=convergence
        )

        # Compute edge
        edge = self.compute_edge(posterior, polymarket_implied)

        approved = edge >= self.min_edge

        logger.info(
            f"Bayesian Analysis: posterior={posterior:.2%}, "
            f"implied={polymarket_implied:.2%}, edge={edge:.2%}, "
            f"approved={approved}"
        )

        return BayesianEdge(
            posterior=posterior,
            implied=polymarket_implied,
            edge=edge,
            approved=approved,
            details={
                'btc_momentum': btc_momentum,
                'btc_volatility': btc_volatility,
                'nas_momentum': nas_momentum,
                'nas_volatility': nas_volatility,
                'correlation': correlation,
                'convergence': convergence,
                'btc_trend': btc_trend.value,
                'nas_trend': nas_trend.value
            }
        )

    def estimate_from_trend(
        self,
        data: pd.DataFrame,
        direction: str  # 'long' or 'short'
    ) -> float:
        """
        Estimate probability from trend only (simplified).

        Args:
            data: OHLCV DataFrame
            direction: 'long' or 'short'

        Returns:
            Estimated probability
        """
        trend = detect_trend(data)

        if direction == 'long':
            if trend == Trend.BULLISH:
                return 0.65
            elif trend == Trend.BEARISH:
                return 0.35
        else:
            if trend == Trend.BEARISH:
                return 0.65
            elif trend == Trend.BULLISH:
                return 0.35

        return 0.50
