"""
Module 1 — MetaAPI Data Collector

Pulls OHLCV data from MetaAPI with validation.
"""

import asyncio
import os
import time
from typing import Dict, Optional
from datetime import datetime
import pandas as pd
import requests
import yaml

from src.utils.logger import setup_logger
from src.utils.validators import validate_ohlcv, DataIntegrityError

logger = setup_logger("CLAWBOT.M1Collector")


class MetaAPICollector:
    """Collects OHLCV data from MetaAPI."""

    def __init__(self, config_path: str = "config/config.yaml"):
        """Initialize collector with config."""
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        self.metaapi_config = config['metaapi']
        # Read from config or environment
        self.account_id = self.metaapi_config['account_id'] or os.environ.get('METAAPI_ACCOUNT_ID', '')
        self.token = self.metaapi_config['token'] or os.environ.get('METAAPI_TOKEN', '')
        self.symbols = self.metaapi_config['symbols']
        self.timeframe_config = self.metaapi_config['timeframes']

        if self.token and self.account_id:
            logger.info(f"MetaAPI: Using real credentials for {self.account_id}")
        else:
            logger.warning("MetaAPI: No credentials - using mock data")

        self.base_url = f"https://api.metaapi.cloud/v3/accounts/{self.account_id}/symbols"

        # Cache for data
        self.data_cache: Dict[str, pd.DataFrame] = {}
        self.last_refresh: Dict[str, float] = {}

        logger.info(f"MetaAPI Collector initialized for: {self.symbols}")

    def _get_timeframe_seconds(self, tf: str) -> int:
        """Get seconds for timeframe."""
        mapping = {'M1': 60, 'M5': 300, 'M15': 900, 'M30': 1800, 'H1': 3600}
        return mapping.get(tf, 300)

    def _should_refresh(self, symbol: str, timeframe: str) -> bool:
        """Check if data needs refresh."""
        key = f"{symbol}_{timeframe}"
        last = self.last_refresh.get(key, 0)
        refresh_rate = self.timeframe_config[timeframe]['refresh']
        return (time.time() - last) >= refresh_rate

    def _fetch_from_api(self, symbol: str, timeframe: str) -> pd.DataFrame:
        """
        Fetch data from MetaAPI (MT5).
        """
        # Check if we have real credentials
        if not self.token or not self.account_id:
            logger.warning("No MetaAPI credentials - using mock data")
            return self._fetch_mock_data(symbol, timeframe)

        # Real MetaAPI call
        import numpy as np

        try:
            # MetaAPI v3 candles endpoint
            url = f"https://api.metaapi.cloud/v3/accounts/{self.account_id}/symbols/{symbol}/candles"
            params = {
                'timeframe': timeframe,
                'count': self.timeframe_config[timeframe]['candles']
            }
            headers = {'Authorization': f'Bearer {self.token}'}

            response = requests.get(url, params=params, headers=headers, timeout=30)
            response.raise_for_status()

            candles_data = response.json()

            # Transform to DataFrame
            data = pd.DataFrame([
                {
                    'timestamp': c['time'],
                    'open': float(c['open']),
                    'high': float(c['high']),
                    'low': float(c['low']),
                    'close': float(c['close']),
                    'volume': float(c.get('tickVolume', 0))
                }
                for c in candles_data
            ])

            data['timestamp'] = pd.to_datetime(data['timestamp'])
            data = data.sort_values('timestamp').reset_index(drop=True)

            logger.info(f"Fetched {len(data)} real candles for {symbol} {timeframe}")
            return data

        except requests.exceptions.RequestException as e:
            logger.error(f"MetaAPI error: {e}, falling back to mock")
            return self._fetch_mock_data(symbol, timeframe)

    def _fetch_mock_data(self, symbol: str, timeframe: str) -> pd.DataFrame:
        """Generate mock data when API unavailable."""
        import numpy as np

        candles = self.timeframe_config[timeframe]['candles']
        tf_seconds = self._get_timeframe_seconds(timeframe)

        now = datetime.now()
        timestamps = [
            now.timestamp() - (candles - i) * tf_seconds
            for i in range(candles)
        ]

        base_price = 45000 if symbol == 'BTCUSD' else 17500

        np.random.seed(hash(symbol + timeframe) % 2**32)
        price_walk = np.cumsum(np.random.randn(candles) * 100)

        data = pd.DataFrame({
            'timestamp': pd.to_datetime(timestamps, unit='s'),
            'open': base_price + price_walk,
            'high': base_price + price_walk + np.abs(np.random.randn(candles) * 50),
            'low': base_price + price_walk - np.abs(np.random.randn(candles) * 50),
            'close': base_price + price_walk + np.random.randn(candles) * 30,
            'volume': np.random.randint(1000, 10000, candles)
        })

        data = data.sort_values('timestamp').reset_index(drop=True)
        return data

    def get_ohlcv(
        self,
        symbol: str,
        timeframe: str,
        force_refresh: bool = False
    ) -> pd.DataFrame:
        """
        Get OHLCV data for symbol/timeframe.

        Args:
            symbol: Trading symbol (NAS100, BTCUSD)
            timeframe: Timeframe (M1, M5, M15)
            force_refresh: Force fresh data fetch

        Returns:
            DataFrame with OHLCV data

        Raises:
            DataIntegrityError: If validation fails
        """
        key = f"{symbol}_{timeframe}"

        if not force_refresh and not self._should_refresh(symbol, timeframe):
            if key in self.data_cache:
                logger.debug(f"Using cached data for {key}")
                return self.data_cache[key].copy()

        # Fetch fresh data
        logger.info(f"Fetching {symbol} {timeframe} from MetaAPI")
        df = self._fetch_from_api(symbol, timeframe)

        # Validate
        validate_ohlcv(df, symbol, timeframe)

        # Cache
        self.data_cache[key] = df
        self.last_refresh[key] = time.time()

        logger.info(f"Fetched {len(df)} candles for {key}")
        return df.copy()

    def get_all_data(self) -> Dict[str, Dict[str, pd.DataFrame]]:
        """
        Get all configured symbol/timeframe data.

        Returns:
            Nested dict: {symbol: {timeframe: DataFrame}}
        """
        result = {}

        for symbol in self.symbols:
            result[symbol] = {}
            for timeframe in self.timeframe_config.keys():
                result[symbol][timeframe] = self.get_ohlcv(symbol, timeframe)

        return result

    def get_latest_price(self, symbol: str) -> float:
        """Get latest close price for symbol (uses M1 timeframe)."""
        df = self.get_ohlcv(symbol, 'M1')
        return float(df['close'].iloc[-1])

    def get_correlation(self, symbol1: str, symbol2: str) -> float:
        """Calculate correlation between two symbols."""
        df1 = self.get_ohlcv(symbol1, 'M15')
        df2 = self.get_ohlcv(symbol2, 'M15')

        # Align timestamps
        merged = pd.merge(
            df1[['timestamp', 'close']],
            df2[['timestamp', 'close']],
            on='timestamp',
            suffixes=(f'_{symbol1}', f'_{symbol2}')
        )

        corr = merged[f'close_{symbol1}'].corr(merged[f'close_{symbol2}'])

        # Handle NaN - default to 0 (no correlation)
        if pd.isna(corr):
            return 0.0

        return float(corr)
