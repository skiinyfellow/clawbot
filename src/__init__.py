"""CLAWBOT - Cross-Market Probability Trader."""

from src.module_1_collector import MetaAPICollector
from src.module_2_fade import LiquidityFadeEngine, FadeSignal
from src.module_3_bayesian import BayesianPriceEngine, BayesianEdge
from src.module_4_polymarket import PolymarketBridge
from src.module_5_sizing import KellySizer, PositionSize
from src.module_6_montecarlo import MonteCarloEngine, MonteCarloReport
from src.module_7_execution import ExecutionHandler, ExecutionReport, Trade
from src.module_8_loop import CLAWBOT

__version__ = "1.0.0"

__all__ = [
    'MetaAPICollector',
    'LiquidityFadeEngine',
    'FadeSignal',
    'BayesianPriceEngine',
    'BayesianEdge',
    'PolymarketBridge',
    'KellySizer',
    'PositionSize',
    'MonteCarloEngine',
    'MonteCarloReport',
    'ExecutionHandler',
    'ExecutionReport',
    'Trade',
    'CLAWBOT'
]
