"""
Module 11 — Backtesting Engine

Uses vectorbt for backtesting and parameter optimization.
Uses quantstats for performance analytics and reporting.

Compatible with DJ Mode strategy (Engine 3).
"""

import numpy as np
import pandas as pd
import vectorbt as vbt
import quantstats as qs
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Tuple
import yaml
import json
import os

from src.utils.logger import setup_logger

# Import real strategy engines
try:
    from src.module_9_suspension import SuspensionBlockEngine, detect_suspension_blocks, update_blocks
    from src.module_10_hourly_fvg import HourlyFVGEngine
    STRATEGIES_AVAILABLE = True
except ImportError:
    STRATEGIES_AVAILABLE = False
    print("Warning: Strategy modules not available")

logger = setup_logger("CLAWBOT.Backtest")


class DJModeBacktester:
    """
    Backtesting engine for DJ Mode strategy using vectorbt + quantstats.

    Features:
    - Fast backtesting with vectorbt
    - Parameter optimization (Kelly, win rate, RR)
    - Performance analytics with quantstats
    - HTML report generation
    """

    def __init__(
        self,
        config_path: str = "config/config.yaml",
        initial_capital: float = 10000
    ):
        """Initialize backtester."""
        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)

        self.initial_capital = initial_capital
        self.reward_risk_ratio = self.config.get('trading', {}).get('dj_mode', {}).get('reward_risk_ratio', 5)
        self.kelly_fraction = self.config.get('trading', {}).get('kelly_fraction', 0.25)
        self.min_risk = self.config.get('trading', {}).get('min_risk', 0.01)
        self.max_risk = self.config.get('trading', {}).get('max_risk', 0.05)

        logger.info(f"DJ Mode Backtester initialized: capital=${initial_capital}, RR={self.reward_risk_ratio}")

    def _calculate_kelly(self, win_rate: float, rr: float = None) -> float:
        """Calculate Kelly percentage."""
        if rr is None:
            rr = self.reward_risk_ratio

        p = win_rate
        q = 1 - p
        b = rr

        kelly = (b * p - q) / b
        fractional_kelly = kelly * self.kelly_fraction
        return max(self.min_risk, min(self.max_risk, fractional_kelly))

    def run_strategy(
        self,
        prices: pd.DataFrame,
        signals: pd.Series,
        win_rate: float = 0.60,
        rr: float = None,
        initial_capital: float = None
    ) -> Dict:
        """
        Run DJ Mode strategy backtest on signals.

        Args:
            prices: DataFrame with OHLCV data
            signals: Series with 1 (long), -1 (short), 0 (flat)
            win_rate: Expected win rate for Kelly calculation
            rr: Reward-to-risk ratio
            initial_capital: Starting capital

        Returns:
            Dictionary with backtest results
        """
        if initial_capital is None:
            initial_capital = self.initial_capital

        if rr is None:
            rr = self.reward_risk_ratio

        # Calculate Kelly
        risk_pct = self._calculate_kelly(win_rate, rr)

        # Create entries and exits from signals
        entries = signals == 1
        exits = signals == -1

        # Run vectorbt backtest
        pf = vbt.Portfolio.from_signals(
            close=prices['close'],
            entries=entries,
            exits=exits,
            init_cash=initial_capital,
            fees=0.001,  # 0.1% fee
            slippage=0.001  # 0.1% slippage
        )

        # Calculate DJ Mode specific metrics
        returns = pf.returns()

        # Win rate from returns
        winning_trades = (returns > 0).sum()
        total_trades = (returns != 0).sum()
        actual_win_rate = winning_trades / total_trades if total_trades > 0 else 0

        # Calculate Kelly-adjusted returns (simulate double after win)
        equity_curve = pf.value()
        results = {
            'total_return': pf.total_return(),
            'sharpe_ratio': pf.sharpe_ratio(),
            'sortino_ratio': pf.sortino_ratio(),
            'max_drawdown': pf.max_drawdown(),
            'win_rate': actual_win_rate,
            'num_trades': total_trades,
            'kelly_used': risk_pct,
            'win_rate_expected': win_rate,
            'rr_used': rr,
            'equity_curve': equity_curve,
            'returns': returns,
            'portfolio': pf
        }

        return results

    def optimize_parameters(
        self,
        prices: pd.DataFrame,
        signals: pd.Series,
        win_rates: List[float] = None,
        rr_ratios: List[float] = None
    ) -> pd.DataFrame:
        """
        Optimize DJ Mode parameters.

        Args:
            prices: DataFrame with OHLCV data
            signals: Series with trading signals
            win_rates: List of win rates to test
            rr_ratios: List of RR ratios to test

        Returns:
            DataFrame with optimization results
        """
        if win_rates is None:
            win_rates = [0.40, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75]

        if rr_ratios is None:
            rr_ratios = [3, 4, 5, 6, 7, 8]

        results = []

        for wr in win_rates:
            for rr in rr_ratios:
                try:
                    result = self.run_strategy(prices, signals, win_rate=wr, rr=rr)

                    results.append({
                        'win_rate': wr,
                        'rr': rr,
                        'kelly': result['kelly_used'],
                        'total_return': result['total_return'],
                        'sharpe': result['sharpe_ratio'],
                        'sortino': result['sortino_ratio'],
                        'max_dd': result['max_drawdown'],
                        'actual_win_rate': result['win_rate'],
                        'num_trades': result['num_trades']
                    })
                except Exception as e:
                    logger.warning(f"Failed for wr={wr}, rr={rr}: {e}")

        df = pd.DataFrame(results)

        if len(df) > 0:
            # Find best by Sharpe ratio
            best_idx = df['sharpe'].idxmax()
            best = df.loc[best_idx]

            logger.info(f"Optimization complete. Best params: win_rate={best['win_rate']}, "
                       f"rr={best['rr']}, Sharpe={best['sharpe']:.2f}, "
                       f"Return={best['total_return']:.2%}")

        return df

    def generate_report(
        self,
        returns: pd.Series,
        output_path: str = "outputs/backtest_report.html",
        strategy_name: str = "DJ Mode"
    ) -> str:
        """
        Generate quantstats HTML report.

        Args:
            returns: Series of returns
            output_path: Path to save HTML report
            strategy_name: Name for the report

        Returns:
            Path to generated report
        """
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        # Extend returns to daily (assuming some trades per day)
        # This is a simplified version - real implementation would use actual timestamps

        qs.reports.html(
            returns=returns,
            title=strategy_name,
            output=output_path,
            download=True
        )

        logger.info(f"Report saved to {output_path}")
        return output_path

    def compare_strategies(
        self,
        prices: pd.DataFrame,
        signals_dict: Dict[str, pd.Series],
        win_rate: float = 0.60
    ) -> pd.DataFrame:
        """
        Compare multiple strategies.

        Args:
            prices: DataFrame with OHLCV data
            signals_dict: Dict of strategy_name -> signals
            win_rate: Expected win rate

        Returns:
            DataFrame comparing strategies
        """
        results = []

        for name, signals in signals_dict.items():
            try:
                result = self.run_strategy(prices, signals, win_rate=win_rate)

                results.append({
                    'strategy': name,
                    'total_return': result['total_return'],
                    'sharpe': result['sharpe_ratio'],
                    'sortino': result['sortino_ratio'],
                    'max_drawdown': result['max_drawdown'],
                    'win_rate': result['win_rate'],
                    'num_trades': result['num_trades']
                })
            except Exception as e:
                logger.warning(f"Failed for strategy {name}: {e}")

        return pd.DataFrame(results)


def generate_sample_data(days: int = 365) -> pd.DataFrame:
    """
    Generate sample OHLCV data for testing.

    Args:
        days: Number of days of data

    Returns:
        DataFrame with OHLCV data
    """
    # Generate realistic price movements
    np.random.seed(42)

    dates = pd.date_range(end=datetime.now(), periods=days * 24, freq='h')

    # Random walk with drift
    returns = np.random.normal(0.0001, 0.01, len(dates))
    close = 10000 * (1 + returns).cumprod()

    # Generate OHLC from close
    high = close * (1 + np.abs(np.random.normal(0, 0.005, len(dates))))
    low = close * (1 - np.abs(np.random.normal(0, 0.005, len(dates))))
    open_price = close * (1 + np.random.normal(0, 0.002, len(dates)))

    volume = np.random.randint(1000, 10000, len(dates))

    df = pd.DataFrame({
        'open': open_price,
        'high': high,
        'low': low,
        'close': close,
        'volume': volume
    }, index=dates)

    return df


def generate_signals(prices: pd.DataFrame, method: str = 'random', prob: float = 0.3) -> pd.Series:
    """
    Generate sample trading signals.

    Args:
        prices: DataFrame with OHLCV data
        method: Signal generation method ('random', 'fvg', 'liquidity')
        prob: Probability of signal

    Returns:
        Series with signals (1=long, -1=short, 0=flat)
    """
    np.random.seed(42)

    signals = pd.Series(0, index=prices.index)

    if method == 'random':
        # Random signals
        for i in range(10, len(prices)):
            if np.random.random() < prob:
                signals.iloc[i] = np.random.choice([1, -1])

    elif method == 'fvg':
        # Simple FVG detection
        for i in range(2, len(prices)):
            fvg = (prices['low'].iloc[i-2] > prices['high'].iloc[i]) and \
                  (prices['low'].iloc[i-1] > prices['high'].iloc[i])
            if fvg:
                signals.iloc[i] = 1
            else:
                # Bearish FVG
                fvg_bearish = (prices['high'].iloc[i-2] < prices['low'].iloc[i]) and \
                              (prices['high'].iloc[i-1] < prices['low'].iloc[i])
                if fvg_bearish:
                    signals.iloc[i] = -1

    elif method == 'liquidity':
        # Liquidity grab detection - price testing highs/lows
        for i in range(10, len(prices)):
            # Check for liquidity grab at highs (potential reversal)
            recent_high = prices['high'].iloc[i-10:i].max()
            current_high = prices['high'].iloc[i]
            if current_high > recent_high * 0.999:  # Near high
                signals.iloc[i] = -1  # Short (expecting fill)
            # Check for liquidity grab at lows
            recent_low = prices['low'].iloc[i-10:i].min()
            current_low = prices['low'].iloc[i]
            if current_low < recent_low * 1.001:  # Near low
                signals.iloc[i] = 1  # Long (expecting fill)

    return signals


def run_all_strategies(
    prices: pd.DataFrame = None,
    days: int = 90,
    win_rate: float = 0.60
) -> pd.DataFrame:
    """
    Run backtest on all available strategies.

    Args:
        prices: Optional price data, or generate sample if None
        days: Days of sample data to generate
        win_rate: Expected win rate for Kelly calculation

    Returns:
        DataFrame comparing all strategies
    """
    if prices is None:
        print("Generating sample data...")
        prices = generate_sample_data(days)

    backtester = DJModeBacktester(initial_capital=10000)

    results = []

    # Strategy 1: Random (baseline)
    print("\n=== Testing Random Signals ===")
    signals = generate_signals(prices, method='random', prob=0.1)
    result = backtester.run_strategy(prices, signals, win_rate=win_rate)
    results.append({
        'Strategy': 'Random (baseline)',
        'Return': result['total_return'],
        'Sharpe': result['sharpe_ratio'],
        'Sortino': result['sortino_ratio'],
        'Max DD': result['max_drawdown'],
        'Win Rate': result['win_rate'],
        'Trades': result['num_trades']
    })

    # Strategy 2: FVG (Bullish/Bearish)
    print("=== Testing FVG Signals ===")
    signals = generate_signals(prices, method='fvg')
    result = backtester.run_strategy(prices, signals, win_rate=win_rate)
    results.append({
        'Strategy': 'FVG (Bull/Bear)',
        'Return': result['total_return'],
        'Sharpe': result['sharpe_ratio'],
        'Sortino': result['sortino_ratio'],
        'Max DD': result['max_drawdown'],
        'Win Rate': result['win_rate'],
        'Trades': result['num_trades']
    })

    # Strategy 3: Liquidity Grab
    print("=== Testing Liquidity Grab Signals ===")
    signals = generate_signals(prices, method='liquidity', prob=0.05)
    result = backtester.run_strategy(prices, signals, win_rate=win_rate)
    results.append({
        'Strategy': 'Liquidity Grab',
        'Return': result['total_return'],
        'Sharpe': result['sharpe_ratio'],
        'Sortino': result['sortino_ratio'],
        'Max DD': result['max_drawdown'],
        'Win Rate': result['win_rate'],
        'Trades': result['num_trades']
    })

    # Strategy 4: Suspension Blocks (real strategy)
    if STRATEGIES_AVAILABLE:
        print("=== Testing Suspension Blocks ===")
        try:
            sb_engine = SuspensionBlockEngine()
            blocks = detect_suspension_blocks(prices)
            updated_blocks = update_blocks(blocks, prices)
            signals = pd.Series(0, index=prices.index)
            for block in updated_blocks:
                if block.get('signal', 0) != 0 and block.get('entry_bar') is not None:
                    bar_idx = block['entry_bar']
                    if bar_idx < len(signals):
                        signals.iloc[bar_idx] = block['signal']
            result = backtester.run_strategy(prices, signals, win_rate=win_rate)
            results.append({
                'Strategy': 'Suspension Blocks',
                'Return': result['total_return'],
                'Sharpe': result['sharpe_ratio'],
                'Sortino': result['sortino_ratio'],
                'Max DD': result['max_drawdown'],
                'Win Rate': result['win_rate'],
                'Trades': result['num_trades']
            })
        except Exception as e:
            print(f"Suspension Blocks error: {e}")

    # Strategy 5: Hourly First FVG (real strategy)
    if STRATEGIES_AVAILABLE:
        print("=== Testing Hourly First FVG ===")
        try:
            hfvg_engine = HourlyFVGEngine()
            signals = pd.Series(0, index=prices.index)
            # Process in chunks to simulate hourly
            for hour in range(24):
                hour_data = prices.iloc[hour*60:(hour+1)*60]  # Approximate hourly chunks
                if len(hour_data) > 0:
                    analysis = hfvg_engine.analyze(hour_data, symbol='TEST')
                    if analysis.get('signal') is not None and analysis['signal'] != 0:
                        signals.iloc[hour*60] = 1 if analysis['signal'] == 'bullish' else -1
            result = backtester.run_strategy(prices, signals, win_rate=win_rate)
            results.append({
                'Strategy': 'Hourly First FVG',
                'Return': result['total_return'],
                'Sharpe': result['sharpe_ratio'],
                'Sortino': result['sortino_ratio'],
                'Max DD': result['max_drawdown'],
                'Win Rate': result['win_rate'],
                'Trades': result['num_trades']
            })
        except Exception as e:
            print(f"Hourly First FVG error: {e}")

    # Summary
    df = pd.DataFrame(results)
    print("\n" + "="*60)
    print("STRATEGY COMPARISON")
    print("="*60)
    print(df.to_string(index=False))

    # Find best
    best_idx = df['Sharpe'].idxmax()
    best = df.loc[best_idx]
    print(f"\nBest Strategy: {best['Strategy']}")
    print(f"  Return: {best['Return']:.2%}")
    print(f"  Sharpe: {best['Sharpe']:.2f}")
    print(f"  Max DD: {best['Max DD']:.2%}")

    return df


# Example usage
if __name__ == "__main__":
    # Run all strategies comparison
    run_all_strategies(days=90, win_rate=0.60)
