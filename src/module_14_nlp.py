"""
CLAWBOT NLP Command Parser
==========================
Parses natural language commands into bot actions.

Examples:
- "backtest NASDAQ last week with engine 1"
- "run live trading engine 2, 3, and 4 on MT5"
- "simulate engine 1 on polymarket"
- "start engine 5 on both markets"
"""

import re
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass


@dataclass
class ParsedCommand:
    """Parsed command result."""
    action: str  # 'backtest', 'live', 'simulate', 'status', 'stop'
    engines: List[int]
    market: str  # 'polymarket', 'mt5', 'both'
    symbol: Optional[str]
    timeframe: Optional[str]
    start_date: Optional[datetime]
    end_date: Optional[datetime]
    days: Optional[int]
    raw: str


class NLPCommandParser:
    """Natural language command parser for CLAWBOT."""

    # Engine keywords
    ENGINE_KEYWORDS = {
        '1': 1, 'one': 1, 'liquidity': 1, 'fade': 1,
        '2': 2, 'two': 2, 'dj': 2, 'dj mode': 2, 'mode': 2,
        '3': 3, 'three': 3, 'suspension': 3, 'blocks': 3,
        '4': 4, 'four': 4, 'hourly': 4, 'fvg': 4,
        '5': 5, 'five': 5, 'lfg': 5, 'structural': 5,
    }

    # Market keywords
    MARKET_KEYWORDS = {
        'polymarket': 'polymarket', 'poly': 'polymarket', 'pm': 'polymarket',
        'mt5': 'mt5', 'meta': 'mt5', 'forex': 'mt5', 'crypto': 'mt5',
        'both': 'both', 'all': 'both', 'everything': 'both',
    }

    # Symbol keywords
    SYMBOL_KEYWORDS = {
        'nasdaq': 'NAS100', 'nas': 'NAS100', 'nas100': 'NAS100', 'ndx': 'NAS100',
        'bitcoin': 'BTC', 'btc': 'BTC', 'bitcoin': 'BTC',
        'ethereum': 'ETH', 'eth': 'ETH',
        'gold': 'XAUUSD', 'xau': 'XAUUSD',
        'sp': 'SPX', 'spx': 'SPX', 'sp500': 'SPX',
    }

    # Timeframe keywords
    TIMEFRAME_KEYWORDS = {
        '1m': '1m', 'one minute': '1m',
        '5m': '5m', 'five minute': '5m', 'five min': '5m',
        '15m': '15m', 'fifteen minute': '15m', 'fifteen min': '15m',
        '1h': '1h', 'hour': '1h', 'one hour': '1h',
        '4h': '4h', 'four hour': '4h',
        '1d': '1d', 'day': '1d', 'daily': '1d',
    }

    # Action keywords
    ACTION_KEYWORDS = {
        'backtest': 'backtest', 'test': 'backtest', 'back test': 'backtest',
        'live': 'live', 'trade': 'live', 'run': 'live', 'start': 'live',
        'simulate': 'simulate', 'simulation': 'simulate', 'demo': 'simulate', 'paper': 'simulate',
        'status': 'status', 'check': 'status', 'health': 'status',
        'stop': 'stop', 'off': 'stop', 'kill': 'stop',
    }

    def parse(self, command: str) -> ParsedCommand:
        """Parse natural language command."""
        command = command.lower().strip()

        # Extract action
        action = self._extract_action(command)

        # Extract engines
        engines = self._extract_engines(command)

        # Extract market
        market = self._extract_market(command)

        # Extract symbol
        symbol = self._extract_symbol(command)

        # Extract timeframe
        timeframe = self._extract_timeframe(command)

        # Extract dates/days
        start_date, end_date, days = self._extract_dates(command)

        return ParsedCommand(
            action=action,
            engines=engines,
            market=market,
            symbol=symbol,
            timeframe=timeframe,
            start_date=start_date,
            end_date=end_date,
            days=days,
            raw=command
        )

    def _extract_action(self, command: str) -> str:
        """Extract action from command."""
        for keyword, action in self.ACTION_KEYWORDS.items():
            if keyword in command:
                return action
        return 'live'  # Default action

    def _extract_engines(self, command: str) -> List[int]:
        """Extract engine numbers from command."""
        engines = set()

        # Look for patterns like "engine 1", "engines 1,2,3", "engine 1 and 2"
        engine_patterns = [
            r'engine[s]?\s+(\d+(?:\s*,\s*\d+)*)',
            r'engine[s]?\s+(\d+(?:\s+and\s+\d+)*)',
            r'(\d)(?:\s*,\s*|\s+and\s+|\s+to\s+)(\d)',
        ]

        for pattern in engine_patterns:
            matches = re.findall(pattern, command)
            for match in matches:
                if isinstance(match, tuple):
                    engines.add(int(match[0]))
                    engines.add(int(match[1]))
                else:
                    for m in str(match).split(','):
                        m = m.strip()
                        if m.isdigit():
                            engines.add(int(m))

        # Also check for engine keywords
        for keyword, num in self.ENGINE_KEYWORDS.items():
            if keyword in command:
                engines.add(num)

        return sorted(list(engines)) if engines else [2]  # Default to engine 2

    def _extract_market(self, command: str) -> str:
        """Extract market from command."""
        for keyword, market in self.MARKET_KEYWORDS.items():
            if keyword in command:
                return market
        return 'both'  # Default to both

    def _extract_symbol(self, command: str) -> Optional[str]:
        """Extract symbol from command."""
        for keyword, symbol in self.SYMBOL_KEYWORDS.items():
            if keyword in command:
                return symbol
        return None

    def _extract_timeframe(self, command: str) -> Optional[str]:
        """Extract timeframe from command."""
        for keyword, tf in self.TIMEFRAME_KEYWORDS.items():
            if keyword in command:
                return tf
        return None

    def _extract_dates(self, command: str) -> Tuple[Optional[datetime], Optional[datetime], Optional[int]]:
        """Extract date range from command."""
        now = datetime.now()
        days = None
        start_date = None
        end_date = now

        # Check for "last week"
        if 'last week' in command:
            days = 7
            start_date = now - timedelta(days=7)

        # Check for "past week"
        elif 'past week' in command:
            days = 7
            start_date = now - timedelta(days=7)

        # Check for "last month"
        elif 'last month' in command:
            days = 30
            start_date = now - timedelta(days=30)

        # Check for "past month"
        elif 'past month' in command:
            days = 30
            start_date = now - timedelta(days=30)

        # Check for "last X days"
        elif 'last' in command and 'day' in command:
            match = re.search(r'last\s+(\d+)\s+day', command)
            if match:
                days = int(match.group(1))
                start_date = now - timedelta(days=days)

        # Check for "past X days"
        elif 'past' in command and 'day' in command:
            match = re.search(r'past\s+(\d+)\s+day', command)
            if match:
                days = int(match.group(1))
                start_date = now - timedelta(days=days)

        # Check for "yesterday"
        elif 'yesterday' in command:
            days = 1
            start_date = now - timedelta(days=1)

        return start_date, end_date, days

    def to_cli_args(self, parsed: ParsedCommand) -> Dict:
        """Convert parsed command to CLI arguments."""
        args = {
            'simulate': parsed.action == 'simulate',
            'engine': parsed.engines[0] if parsed.engines else 2,
            'market': parsed.market,
        }

        if parsed.symbol:
            args['symbol'] = parsed.symbol

        if parsed.timeframe:
            args['timeframe'] = parsed.timeframe

        if parsed.days:
            args['days'] = parsed.days

        return args

    def explain(self, parsed: ParsedCommand) -> str:
        """Generate human-readable explanation of parsed command."""
        parts = []

        # Action
        if parsed.action == 'backtest':
            parts.append("Backtest")
        elif parsed.action == 'simulate':
            parts.append("Simulate")
        elif parsed.action == 'live':
            parts.append("Live trade")
        else:
            parts.append(parsed.action.capitalize())

        # Engines
        if parsed.engines:
            if len(parsed.engines) == 1:
                parts.append(f"Engine {parsed.engines[0]}")
            else:
                parts.append(f"Engines {', '.join(map(str, parsed.engines))}")

        # Market
        parts.append(f"on {parsed.market}")

        # Symbol
        if parsed.symbol:
            parts.append(f"using {parsed.symbol}")

        # Timeframe
        if parsed.timeframe:
            parts.append(f"({parsed.timeframe})")

        # Date range
        if parsed.days:
            parts.append(f"for past {parsed.days} days")
        elif parsed.start_date:
            parts.append(f"from {parsed.start_date.strftime('%Y-%m-%d')}")

        return ' '.join(parts)


def parse_command(command: str) -> ParsedCommand:
    """Convenience function to parse a command."""
    parser = NLPCommandParser()
    return parser.parse(command)


if __name__ == '__main__':
    # Test examples
    parser = NLPCommandParser()

    examples = [
        "backtest NASDAQ last week with engine 1",
        "run live trading engine 2, 3, and 4 on MT5",
        "simulate engine 1 on polymarket",
        "start engine 5 on both markets",
        "backtest BTC on 15m for past month using engine 5",
        "run engine 1 and 2 on polymarket",
    ]

    for ex in examples:
        result = parser.parse(ex)
        print(f"\nInput: {ex}")
        print(f"  Action: {result.action}")
        print(f"  Engines: {result.engines}")
        print(f"  Market: {result.market}")
        print(f"  Symbol: {result.symbol}")
        print(f"  Timeframe: {result.timeframe}")
        print(f"  Days: {result.days}")
        print(f"  Explain: {parser.explain(result)}")
