"""
Module 8 — CLAWBOT Autonomous Loop

Main trading loop that orchestrates all modules.
"""

import time
import os
import signal
import threading
from typing import Optional, Dict, Any
from datetime import datetime
from pathlib import Path
import yaml

from src.utils.logger import setup_logger
from src.utils.indicators import Signal
from src.utils.validators import DataIntegrityError
from src.utils.telegram import TelegramNotifier
from src.module_1_collector import MetaAPICollector
from src.module_2_fade import LiquidityFadeEngine
from src.module_3_bayesian import BayesianPriceEngine
from src.module_4_polymarket import PolymarketBridge
from src.module_5_sizing import KellySizer
from src.module_6_montecarlo import MonteCarloEngine
from src.module_7_execution import ExecutionHandler
from src.module_9_suspension import SuspensionBlockEngine
from src.module_10_hourly_fvg import HourlyFVGEngine

logger = setup_logger("CLAWBOT.M8Loop")

# 24/7 Control files
CLAWBOT_DIR = Path(__file__).parent.parent
ON_SWITCH_FILE = CLAWBOT_DIR / ".clawbot_on"
OFF_SWITCH_FILE = CLAWBOT_DIR / ".clawbot_off"
HEALTH_FILE = CLAWBOT_DIR / ".clawbot_health"


class CLAWBOT:
    """
    Main CLAWBOT trading system.

    Orchestrates all modules in the autonomous loop.
    """

    def __init__(self, config_path: str = "config/config.yaml"):
        """Initialize CLAWBOT."""
        # Load config
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        self.config = config

        # Initialize all modules
        logger.info("Initializing CLAWBOT modules...")

        self.collector = MetaAPICollector(config_path)
        self.fade_engine = LiquidityFadeEngine(config_path)
        self.bayesian_engine = BayesianPriceEngine(config_path)
        self.polymarket = PolymarketBridge(config_path)
        self.kelly_sizer = KellySizer(config_path)
        self.monte_carlo = MonteCarloEngine(config_path)
        self.execution = ExecutionHandler(config_path, self.polymarket)

        # Suspension Block engine (Engine 5)
        self.suspension_engine = SuspensionBlockEngine(config_path)

        # Hourly FVG engine (Engine 6)
        self.hourly_fvg_engine = HourlyFVGEngine(config_path)

        # Telegram notifications
        self.telegram = TelegramNotifier()

        # Trading state
        self.capital = float(os.getenv('INITIAL_CAPITAL', '10000'))
        self.running = False
        self.paused = False

        # Track metrics
        self.win_rate = 0.55  # Default
        self.reward_risk = 1.5  # Default

        # 24/7 features
        self.cycle_count = 0
        self.last_cycle_time = time.time()
        self.consecutive_errors = 0
        self.max_consecutive_errors = 5

        # Create health file
        self._update_health("starting")

        logger.info(f"CLAWBOT initialized with capital: ${self.capital:.2f}")

    # ========== ON/OFF SWITCH ==========

    def turn_on(self):
        """Turn CLAWBOT on (remove off file, create on file)."""
        OFF_SWITCH_FILE.unlink(missing_ok=True)
        ON_SWITCH_FILE.write_text(datetime.now().isoformat())
        self.paused = False
        logger.info("CLAWBOT turned ON")

    def turn_off(self):
        """Turn CLAWBOT off (create off file)."""
        ON_SWITCH_FILE.unlink(missing_ok=True)
        OFF_SWITCH_FILE.write_text(datetime.now().isoformat())
        self.paused = True
        logger.info("CLAWBOT turned OFF")

    def is_on(self) -> bool:
        """Check if CLAWBOT is switched on."""
        # Off switch takes priority
        if OFF_SWITCH_FILE.exists():
            return False
        # On switch or default on
        return ON_SWITCH_FILE.exists() or not OFF_SWITCH_FILE.exists()

    # ========== HEALTH CHECK ==========

    def _update_health(self, status: str):
        """Update health file for monitoring."""
        try:
            HEALTH_FILE.write_text(f"{status}|{int(time.time())}|{self.cycle_count}")
        except Exception:
            pass

    def health_check(self) -> Dict[str, Any]:
        """Get health status."""
        return {
            "running": self.running,
            "paused": self.paused,
            "is_on": self.is_on(),
            "cycle_count": self.cycle_count,
            "last_cycle": self.last_cycle_time,
            "consecutive_errors": self.consecutive_errors,
            "capital": self.capital,
            "uptime": time.time() - self.last_cycle_time if self.last_cycle_time else 0
        }

    # ========== MAIN LOOP WITH 24/7 FEATURES ==========

    def start(self):
        """Start the autonomous trading loop."""
        self.running = True
        logger.info("=" * 60)
        logger.info("CLAWBOT AUTONOMOUS LOOP STARTED")
        logger.info("=" * 60)

        # Register signal handlers
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

        # Turn on by default
        self.turn_on()

        # Send startup notification
        self.telegram.alert_startup()

        while self.running:
            # Check on/off switch
            if not self.is_on():
                logger.info("CLAWBOT is OFF - waiting...")
                self._update_health("off")
                time.sleep(10)
                continue

            if self.paused:
                time.sleep(1)
                self._update_health("paused")
                continue

            try:
                self._trading_cycle()
                self.consecutive_errors = 0  # Reset on success

            except DataIntegrityError as e:
                self.consecutive_errors += 1
                logger.error(f"DATA INTEGRITY ERROR: {e}")
                logger.warning("Skipping cycle due to data error")
                self.telegram.alert_error(str(e), "Data Integrity")

            except Exception as e:
                self.consecutive_errors += 1
                logger.error(f"Error in trading cycle: {e}")
                self.telegram.alert_error(str(e), "Trading Cycle")

                # Auto-restart if too many errors
                if self.consecutive_errors >= self.max_consecutive_errors:
                    logger.critical(f"Too many errors ({self.consecutive_errors}) - restarting...")
                    self._update_health("restarting")
                    time.sleep(30)  # Wait before retry
                    continue

            # Update health
            self.cycle_count += 1
            self.last_cycle_time = time.time()
            self._update_health("running")

            # Send periodic health update (every 10 cycles)
            if self.cycle_count % 10 == 0:
                self.telegram.alert_health("running", self.cycle_count)

            # Process Telegram queue
            self.telegram.process_queue()

            # Sleep between cycles (1 minute)
            time.sleep(60)

        self.shutdown()

    def pause(self):
        """Pause trading."""
        self.paused = True
        self._update_health("paused")
        logger.info("CLAWBOT paused")

    def resume(self):
        """Resume trading."""
        self.paused = False

    def pause(self):
        """Pause trading."""
        self.paused = True
        logger.info("CLAWBOT paused")

    def resume(self):
        """Resume trading."""
        self.paused = False
        logger.info("CLAWBOT resumed")

    def stop(self):
        """Stop the trading loop."""
        self.running = False
        logger.info("CLAWBOT stopping...")

    def shutdown(self):
        """Clean shutdown."""
        logger.info("CLAWBOT shutdown complete")
        summary = self.execution.get_trade_summary()
        logger.info(f"Final Summary: {summary}")
        self.telegram.alert_shutdown()
        self.telegram.process_queue()

    def _signal_handler(self, signum, frame):
        """Handle shutdown signals."""
        logger.info(f"Received signal {signum}")
        self.stop()

    def _run_suspension_cycle(self):
        """
        Run Suspension Block strategy cycle (Engine 5).

        Uses 3-candle patterns with wick gaps + volume imbalances.
        """
        logger.info("[SUSPENSION] Running Suspension Block cycle...")

        # Pull data
        data = self.collector.get_all_data()

        # Analyze each symbol
        all_signals = {}
        for symbol in self.collector.symbols:
            if symbol in data and 'M15' in data[symbol]:
                result = self.suspension_engine.analyze(
                    data[symbol]['M15'],
                    symbol
                )
                all_signals[symbol] = result
                logger.info(f"  {symbol}: {result['signal'].value} (conf: {result['confidence']:.1%})")

        # Find best signal
        best_signal = None
        best_symbol = None
        for symbol, signal_data in all_signals.items():
            if signal_data['signal'] != Signal.NO_TRADE:
                if best_signal is None or signal_data['confidence'] > best_signal['confidence']:
                    best_signal = signal_data
                    best_symbol = symbol

        if best_signal and best_signal['confidence'] > 0:
            details = best_signal['details']
            logger.info(f"  TRADE: {best_signal['signal'].value} {best_symbol}")
            logger.info(f"    Entry: {details.get('entry_price')}, Stop: {details.get('stop')}")
            logger.info(f"    Target: {details.get('eq_target')}, R:R: {details.get('rr_ratio')}")

            # Calculate position size
            position_size = self.kelly_sizer.calculate_position_size(
                win_rate=self.win_rate,
                reward_risk_ratio=details.get('rr_ratio', 2.0),
                capital=self.capital,
                confidence=best_signal['confidence']
            )

            # Execute (would go to MT5 in real mode)
            logger.info(f"  EXECUTED: ${position_size.dollar_amount:.2f}")
            self.telegram.alert_trade(
                direction=best_signal['signal'].value,
                symbol=best_symbol,
                amount=position_size.dollar_amount,
                entry=details.get('entry_price', 0),
                reason=f"Suspension Block {details.get('direction')}"
            )
        else:
            logger.info("  No valid suspension block signals")

        logger.info("[SUSPENSION] Cycle complete")

    def _run_hourly_fvg_cycle(self):
        """
        Run Hourly First FVG strategy cycle (Engine 6).

        Uses first FVG of each hour with hourly statistics.
        """
        logger.info("[HOURLY FVG] Running Hourly First FVG cycle...")

        # Pull data
        data = self.collector.get_all_data()

        # Analyze each symbol
        all_signals = {}
        for symbol in self.collector.symbols:
            if symbol in data and 'M15' in data[symbol]:
                result = self.hourly_fvg_engine.analyze(
                    data[symbol]['M15'],
                    symbol
                )
                all_signals[symbol] = result
                logger.info(f"  {symbol}: {result['signal'].value} (conf: {result['confidence']:.1%})")

        # Find best signal
        best_signal = None
        best_symbol = None
        for symbol, signal_data in all_signals.items():
            if signal_data['signal'] != Signal.NO_TRADE:
                if best_signal is None or signal_data['confidence'] > best_signal['confidence']:
                    best_signal = signal_data
                    best_symbol = symbol

        if best_signal and best_signal['confidence'] > 0:
            details = best_signal['details']
            logger.info(f"  TRADE: {best_signal['signal'].value} {best_symbol}")
            logger.info(f"    Entry: {details.get('entry_price')}, Stop: {details.get('stop')}")
            logger.info(f"    Target: {details.get('target')}, R:R: {details.get('rr_ratio')}")
            logger.info(f"    Hour: {details.get('hour')}, Continuation: {details.get('continuation_pct')}%")

            # Calculate position size
            position_size = self.kelly_sizer.calculate_position_size(
                win_rate=self.win_rate,
                reward_risk_ratio=details.get('rr_ratio', 2.0),
                capital=self.capital,
                confidence=best_signal['confidence']
            )

            # Execute (would go to MT5 in real mode)
            logger.info(f"  EXECUTED: ${position_size.dollar_amount:.2f}")
            self.telegram.alert_trade(
                direction=best_signal['signal'].value,
                symbol=best_symbol,
                amount=position_size.dollar_amount,
                entry=details.get('entry_price', 0),
                reason=f"Hourly FVG {details.get('direction')} Hour {details.get('hour')}"
            )
        else:
            logger.info("  No valid hourly FVG signals")

        logger.info("[HOURLY FVG] Cycle complete")

    def _trading_cycle(self):
        """Execute one trading cycle."""
        cycle_start = datetime.now()
        logger.info(f"\n{'='*50}")
        logger.info(f"CYCLE START: {cycle_start.strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"{'='*50}")

        # Check which engine is selected
        engine = self.config.get('engine', 3)

        # Engine 5: Suspension Block Strategy (MT5 only)
        if engine == 5:
            return self._run_suspension_cycle()

        # Engine 6: Hourly First FVG Strategy (MT5 only)
        if engine == 6:
            return self._run_hourly_fvg_cycle()

        # Step 1: Pull MetaAPI data
        logger.info("[1/8] Pulling MetaAPI data...")
        data = self.collector.get_all_data()

        # Step 2: Update liquidity map
        logger.info("[2/8] Updating liquidity map...")
        liquidity_map = self.fade_engine.get_liquidity_map(data)

        # Step 3: Compute fade signals using Liquidity Grab -> First FVG trigger
        logger.info("[3/8] Computing liquidity grab + FVG triggers...")
        fade_signals = {}

        for symbol in self.collector.symbols:
            if symbol in data and 'M15' in data[symbol]:
                # Use new sequential trigger: Liquidity Grab -> First FVG
                signal = self.fade_engine.analyze_liquidity_grab_trigger(
                    data[symbol]['M15'],  # Use M15 for main signals
                    symbol,
                    'M15'
                )
                fade_signals[symbol] = signal

                trigger_info = signal.details.get('trigger_reason', 'N/A')
                logger.info(
                    f"  {symbol}: {signal.signal.value} "
                    f"(confidence: {signal.confidence:.1%}, {trigger_info})"
                )

        # Step 4: Compute Bayesian posterior
        logger.info("[4/8] Computing Bayesian probability...")

        # Get Polymarket implied
        markets = self.polymarket.get_markets()
        if not markets:
            logger.warning("No Polymarket markets available")
            return

        market_id = markets[0]['id']
        polymarket_implied = self.polymarket.get_market_price(market_id)

        # Correlation
        correlation = self.collector.get_correlation('BTCUSD', 'NAS100')

        # Bayesian analysis
        btc_data = data.get('BTCUSD', {}).get('M15')
        nas_data = data.get('NAS100', {}).get('M15')

        if btc_data is not None and nas_data is not None:
            bayesian_edge = self.bayesian_engine.analyze_market(
                btc_data=btc_data,
                nas_data=nas_data,
                correlation=correlation,
                polymarket_implied=polymarket_implied
            )
            logger.info(f"  Edge: {bayesian_edge.edge:.2%}, Approved: {bayesian_edge.approved}")
        else:
            logger.warning("Missing data for Bayesian analysis")
            bayesian_edge = None

        # Step 5: Check Polymarket liquidity
        logger.info("[5/8] Checking Polymarket liquidity...")
        polymarket_liquid = self.polymarket.check_liquidity(market_id)
        logger.info(f"  Liquidity OK: {polymarket_liquid}")

        # Step 6: Run Monte Carlo
        logger.info("[6/8] Running Monte Carlo simulation...")
        mc_result = self.monte_carlo.run_simulation(
            initial_capital=self.capital,
            win_rate=self.win_rate,
            reward_risk_ratio=self.reward_risk,
            risk_per_trade=0.02  # 2% risk
        )
        logger.info(f"  Risk of Ruin: {mc_result.risk_of_ruin:.2%}, Approved: {mc_result.approved}")

        # Step 7: Calculate Kelly size
        logger.info("[7/8] Calculating Kelly position size...")

        # Get the best signal (any symbol with LONG or SHORT)
        best_signal = None
        best_symbol = None
        for symbol, signal in fade_signals.items():
            if signal.signal != Signal.NO_TRADE:
                if best_signal is None or signal.confidence > best_signal.confidence:
                    best_signal = signal
                    best_symbol = symbol

        if best_signal and bayesian_edge:
            position_size = self.kelly_sizer.calculate_position_size(
                win_rate=self.win_rate,
                reward_risk_ratio=self.reward_risk,
                capital=self.capital,
                confidence=best_signal.confidence
            )
            logger.info(f"  Position: ${position_size.dollar_amount:.2f}")
        else:
            position_size = None
            logger.info("  No valid signal for sizing")

        # Step 8: Execute or skip
        logger.info("[8/8] Execution check...")

        if best_signal and bayesian_edge and position_size:
            can_trade, reasons = self.execution.can_trade(
                fade_signal=best_signal.signal,
                bayesian_edge=bayesian_edge,
                polymarket_liquid=polymarket_liquid,
                monte_carlo_approved=mc_result.approved,
                capital=self.capital
            )

            if can_trade:
                # Determine outcome index (simplified - use 0)
                outcome = 0 if best_signal.signal == Signal.LONG else 1

                result = self.execution.execute_trade(
                    market_id=market_id,
                    signal=best_signal.signal,
                    position_size=position_size,
                    bayesian_edge=bayesian_edge,
                    outcome_index=outcome
                )

                if result.success:
                    logger.info(f"  TRADE EXECUTED: {best_signal.signal.value}")
                    self.telegram.alert_trade(
                        direction=best_signal.signal.value,
                        symbol=best_symbol,
                        amount=position_size.dollar_amount,
                        entry=polymarket_implied,
                        reason=best_signal.details.get('trigger_reason', 'Liquidity Grab + FVG')
                    )
            else:
                logger.info(f"  SKIPPED: {reasons}")
        else:
            logger.info("  SKIPPED: No valid trade conditions")

        # Log summary
        cycle_time = (datetime.now() - cycle_start).total_seconds()
        summary = self.execution.get_trade_summary()
        logger.info(f"CYCLE COMPLETE: {cycle_time:.1f}s | {summary}")

    def update_metrics(self, win_rate: float = None, reward_risk: float = None):
        """Update trading metrics (can be called from external source)."""
        if win_rate is not None:
            self.win_rate = win_rate
        if reward_risk is not None:
            self.reward_risk = reward_risk

        logger.info(f"Metrics updated: win_rate={self.win_rate:.1%}, RR={self.reward_risk:.2f}")

    def get_status(self) -> Dict[str, Any]:
        """Get current system status."""
        return {
            'running': self.running,
            'paused': self.paused,
            'capital': self.capital,
            'win_rate': self.win_rate,
            'reward_risk': self.reward_risk,
            'trade_summary': self.execution.get_trade_summary()
        }
