"""
Module 7 — Execution Handler

Executes approved trades on Polymarket.
"""

import time
from typing import Optional, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime
import yaml

from src.utils.logger import setup_logger
from src.utils.indicators import Signal
from src.module_4_polymarket import PolymarketBridge, TradeResult
from src.module_5_sizing import PositionSize
from src.module_3_bayesian import BayesianEdge

logger = setup_logger("CLAWBOT.M7Execution")


@dataclass
class Trade:
    """Trade record."""
    id: str
    timestamp: datetime
    market_id: str
    signal: Signal
    position_size: PositionSize
    bayesian_edge: BayesianEdge
    entry_price: float
    status: str = "pending"  # pending, filled, closed
    exit_price: Optional[float] = None
    pnl: Optional[float] = None
    notes: str = ""


@dataclass
class ExecutionReport:
    """Execution result."""
    success: bool
    trade: Optional[Trade]
    message: str
    should_trade: bool
    skip_reasons: list = field(default_factory=list)


class ExecutionHandler:
    """Handles trade execution with pre-trade checks."""

    def __init__(
        self,
        config_path: str = "config/config.yaml",
        polymarket_bridge: PolymarketBridge = None
    ):
        """Initialize execution handler."""
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        self.config = config['execution']
        self.simulate = self.config['simulate']

        # Components
        self.polymarket = polymarket_bridge or PolymarketBridge(config_path)

        # Trade tracking
        self.trade_history: list = []
        self.active_trades: list = []

        # Daily counters
        self.trades_today = 0
        self.last_trade_date = datetime.now().date()

        logger.info(f"Execution Handler initialized (simulate={self.simulate})")

    def can_trade(
        self,
        fade_signal: Signal,
        bayesian_edge: BayesianEdge,
        polymarket_liquid: bool,
        monte_carlo_approved: bool,
        capital: float
    ) -> tuple[bool, list]:
        """
        Check if all conditions are met to execute.

        Args:
            fade_signal: Liquidity fade signal
            bayesian_edge: Bayesian probability edge
            polymarket_liquid: Polymarket liquidity check
            monte_carlo_approved: Monte Carlo approval
            capital: Current capital

        Returns:
            Tuple of (can_trade, skip_reasons)
        """
        reasons = []

        # Check 1: Valid signal
        if fade_signal == Signal.NO_TRADE:
            reasons.append("No liquidity fade signal")

        # Check 2: Bayesian edge threshold
        if not bayesian_edge.approved:
            reasons.append(f"Bayesian edge insufficient: {bayesian_edge.edge:.2%} < {bayesian_edge.details.get('min_edge', '8%')}")

        # Check 3: Polymarket liquidity
        if not polymarket_liquid:
            reasons.append("Insufficient Polymarket liquidity")

        # Check 4: Monte Carlo approval
        if not monte_carlo_approved:
            reasons.append("Monte Carlo risk check failed")

        # Check 5: Capital
        if capital <= 0:
            reasons.append("Insufficient capital")

        # Check 6: Daily trade limit
        self._check_daily_reset()
        if self.trades_today >= self.config.get('max_daily_trades', 10):
            reasons.append(f"Daily trade limit reached ({self.trades_today})")

        can_trade = len(reasons) == 0

        if can_trade:
            logger.info("All trade conditions approved")
        else:
            logger.info(f"Trade skipped: {reasons}")

        return can_trade, reasons

    def execute_trade(
        self,
        market_id: str,
        signal: Signal,
        position_size: PositionSize,
        bayesian_edge: BayesianEdge,
        outcome_index: int = 0
    ) -> ExecutionReport:
        """
        Execute a trade on Polymarket.

        Args:
            market_id: Polymarket market ID
            signal: LONG or SHORT
            position_size: Calculated position size
            bayesian_edge: Bayesian edge details
            outcome_index: Outcome index (0 or 1)

        Returns:
            ExecutionReport
        """
        # Create trade record
        trade_id = f"trade_{int(time.time() * 1000)}"

        trade = Trade(
            id=trade_id,
            timestamp=datetime.now(),
            market_id=market_id,
            signal=signal,
            position_size=position_size,
            bayesian_edge=bayesian_edge,
            entry_price=0.0,  # Will be filled
            status="pending"
        )

        # Check simulation mode
        if self.simulate:
            logger.info(f"[SIMULATION] Would execute {signal.value} for ${position_size.dollar_amount:.2f}")
            trade.status = "simulated"
            trade.entry_price = self.polymarket.get_market_price(market_id)
            self.trade_history.append(trade)
            self.trades_today += 1

            return ExecutionReport(
                success=True,
                trade=trade,
                message="Simulated trade executed",
                should_trade=True
            )

        # Execute real trade
        side = "buy" if signal == Signal.LONG else "sell"

        try:
            result = self.polymarket.place_order(
                market_id=market_id,
                outcome=outcome_index,
                amount=position_size.dollar_amount,
                side=side
            )

            if result.success:
                trade.status = "filled"
                trade.entry_price = result.filled_price
                self.active_trades.append(trade)
                self.trade_history.append(trade)
                self.trades_today += 1

                logger.info(
                    f"Trade executed: {signal.value} {market_id} @ ${result.filled_price:.4f} "
                    f"(${position_size.dollar_amount:.2f})"
                )

                return ExecutionReport(
                    success=True,
                    trade=trade,
                    message=f"Trade filled at ${result.filled_price:.4f}",
                    should_trade=True
                )
            else:
                logger.error(f"Trade failed: {result.message}")
                return ExecutionReport(
                    success=False,
                    trade=trade,
                    message=result.message,
                    should_trade=False
                )

        except Exception as e:
            logger.error(f"Trade execution error: {e}")
            return ExecutionReport(
                success=False,
                trade=trade,
                message=str(e),
                should_trade=False
            )

    def close_trade(
        self,
        trade_id: str,
        exit_price: float = None
    ) -> Optional[Trade]:
        """
        Close an active trade.

        Args:
            trade_id: Trade ID to close
            exit_price: Exit price (optional, uses market if None)

        Returns:
            Updated Trade or None
        """
        trade = None
        for t in self.active_trades:
            if t.id == trade_id:
                trade = t
                break

        if not trade:
            logger.warning(f"Trade {trade_id} not found")
            return None

        # Get exit price if not provided
        if exit_price is None:
            exit_price = self.polymarket.get_market_price(trade.market_id)

        # Calculate P&L
        if trade.signal == Signal.LONG:
            pnl = (exit_price - trade.entry_price) * trade.position_size.dollar_amount / trade.entry_price
        else:
            pnl = (trade.entry_price - exit_price) * trade.position_size.dollar_amount / trade.entry_price

        trade.exit_price = exit_price
        trade.pnl = pnl
        trade.status = "closed"

        self.active_trades.remove(trade)

        logger.info(
            f"Trade closed: {trade_id} @ ${exit_price:.4f}, PnL: ${pnl:.2f}"
        )

        return trade

    def get_open_positions_value(self) -> float:
        """Get total value of open positions."""
        return sum(t.position_size.dollar_amount for t in self.active_trades)

    def get_total_pnl(self) -> float:
        """Get total P&L from closed trades."""
        return sum(t.pnl or 0 for t in self.trade_history if t.status == "closed")

    def _check_daily_reset(self):
        """Reset daily counters if new day."""
        today = datetime.now().date()
        if today != self.last_trade_date:
            self.trades_today = 0
            self.last_trade_date = today

    def get_trade_summary(self) -> Dict[str, Any]:
        """Get current trading summary."""
        self._check_daily_reset()

        return {
            'active_trades': len(self.active_trades),
            'total_trades': len(self.trade_history),
            'trades_today': self.trades_today,
            'total_pnl': self.get_total_pnl(),
            'open_value': self.get_open_positions_value()
        }
