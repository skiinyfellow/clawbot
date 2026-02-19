"""
CLAWBOT - Cross-Market Probability Trader

Main entry point with 24/7 control features.
"""

import os
import sys
import argparse
import signal
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Load environment
from dotenv import load_dotenv
load_dotenv()

from src.module_8_loop import CLAWBOT, ON_SWITCH_FILE, OFF_SWITCH_FILE, HEALTH_FILE
from src.module_14_nlp import NLPCommandParser
from src.utils.logger import setup_logger

logger = setup_logger("CLAWBOT.main")

ENGINE_NAMES = {
    1: "Liquidity Fade",
    2: "DJ Mode",
    3: "Suspension Blocks",
    4: "Hourly First FVG",
    5: "LFG"
}

ENGINE_DESCRIPTIONS = {
    1: "5% risk, 1:5 RR, Polymarket & MT5",
    2: "Kelly sizing, Double after win, Vault 25%",
    3: "3-candle patterns with gaps + imbalances",
    4: "First FVG each hour with stats",
    5: "Liquidity + FVG + HTF for 5-min Polymarket"
}

MARKET_NAMES = {
    "polymarket": "Polymarket (Probability)",
    "mt5": "MT5 (Forex/Crypto)",
    "both": "Both Markets"
}


def cmd_on():
    """Turn CLAWBOT on."""
    OFF_SWITCH_FILE.unlink(missing_ok=True)
    ON_SWITCH_FILE.write_text("cli_on")
    print("CLAWBOT is now ON")


def cmd_off():
    """Turn CLAWBOT off."""
    ON_SWITCH_FILE.unlink(missing_ok=True)
    OFF_SWITCH_FILE.write_text("cli_off")
    print("CLAWBOT is now OFF")


def cmd_status():
    """Show CLAWBOT status."""
    if HEALTH_FILE.exists():
        content = HEALTH_FILE.read_text().strip()
        parts = content.split('|')
        print(f"Status: {parts[0]}")
        print(f"Cycles: {parts[2]}")
    else:
        print("CLAWBOT not running")

    print(f"Switch files:")
    print(f"  ON:  {ON_SWITCH_FILE.exists()}")
    print(f"  OFF: {OFF_SWITCH_FILE.exists()}")


def cmd_engines():
    """List available engines."""
    print("\n CLAWBOT ENGINES:")
    print("=" * 50)
    for num, name in ENGINE_NAMES.items():
        desc = ENGINE_DESCRIPTIONS[num]
        print(f"  {num} - {name}")
        print(f"     {desc}")
        print()
    print("MARKETS: All engines support Polymarket & MT5")
    print("Change engine in config/config.yaml")
    print("Change market: --market polymarket|mt5|both")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="CLAWBOT - Cross-Market Probability Trader",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                    Start CLAWBOT
  python main.py --simulate         Start in simulation mode
  python main.py --engine 3          Use DJ Mode (Polymarket)
  python main.py engines             List available engines
  python main.py on                  Turn on (while running)
  python main.py off                 Turn off (while running)
  python main.py status              Show status
        """
    )
    parser.add_argument(
        'command',
        nargs='?',
        choices=['on', 'off', 'status', 'engines'],
        help='Control command: on, off, status, engines'
    )
    parser.add_argument(
        '--config',
        default='config/config.yaml',
        help='Path to config file'
    )
    parser.add_argument(
        '--simulate',
        action='store_true',
        help='Run in simulation mode'
    )
    parser.add_argument(
        '--capital',
        type=float,
        default=10000,
        help='Initial capital'
    )
    parser.add_argument(
        '--engine',
        type=int,
        choices=[1, 2, 3, 4, 5],
        help='Trading engine (1-5)'
    )
    parser.add_argument(
        '--days',
        type=int,
        help='Number of days for backtest'
    )
    parser.add_argument(
        '--market',
        type=str,
        choices=['polymarket', 'mt5', 'both'],
        default='both',
        help='Market to trade on (polymarket, mt5, or both)'
    )
    parser.add_argument(
        '--command', '-c',
        type=str,
        help='Natural language command (e.g., "backtest engine 1 on polymarket")'
    )
    parser.add_argument(
        '--log-level',
        default='INFO',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        help='Logging level'
    )

    args = parser.parse_args()

    # Handle NLP command
    if args.command:
        nlp = NLPCommandParser()
        parsed = nlp.parse(args.command)
        print(f"\nParsed: {nlp.explain(parsed)}")
        
        # Override args with parsed values
        if parsed.action == 'simulate':
            args.simulate = True
        if parsed.engines:
            args.engine = parsed.engines[0]
        if parsed.market:
            args.market = parsed.market
        if hasattr(parsed, 'days') and parsed.days:
            args.days = parsed.days

    # Handle control commands
    if args.command == 'on':
        cmd_on()
        return
    elif args.command == 'off':
        cmd_off()
        return
    elif args.command == 'status':
        cmd_status()
        return
    elif args.command == 'engines':
        cmd_engines()
        return

    # Set capital
    os.environ['INITIAL_CAPITAL'] = str(args.capital)

    # Load config
    import yaml
    config_path = Path(args.config)
    if config_path.exists():
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

    # Override engine if specified
    if args.engine:
        config['engine'] = args.engine
        logger.info(f"Engine override: {args.engine}")

    # Override simulate in config
    if args.simulate:
        config['execution']['simulate'] = True
        logger.info("Simulation mode enabled")

    # Show engine info
    engine = config.get('engine', 3)
    engine_name = ENGINE_NAMES.get(engine, "Unknown")
    market = args.market
    market_name = MARKET_NAMES.get(market, market)
    print("=" * 50)
    print(f"CLAWBOT - {engine_name}")
    print(f"Market: {market_name}")
    print("=" * 50)

    # Create and start CLAWBOT
    logger.info("Starting CLAWBOT...")
    logger.info(f"Config: {args.config}")
    logger.info(f"Capital: ${args.capital:.2f}")
    logger.info(f"Engine: {engine} ({engine_name})")
    logger.info(f"Market: {market_name}")

    bot = CLAWBOT(config_path=args.config)

    def signal_handler(sig, frame):
        logger.info("Shutdown signal received")
        bot.running = False

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    print("\nCONTROL:")
    print("  python main.py on      - Turn on")
    print("  python main.py off    - Turn off")
    print("  python main.py status - Show status")
    print("  python main.py engines - List engines")
    print("=" * 50)

    try:
        bot.start()
    except KeyboardInterrupt:
        logger.info("Shutdown requested")
    except Exception as e:
        logger.error(f"Fatal error: {e}")


if __name__ == '__main__':
    main()
