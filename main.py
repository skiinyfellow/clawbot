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
from src.utils.logger import setup_logger
from src.utils import logger as logger_module

logger = setup_logger("CLAWBOT.main")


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


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="CLAWBOT - Cross-Market Probability Trader",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                    Start CLAWBOT
  python main.py --simulate         Start in simulation mode
  python main.py on                  Turn on (while running)
  python main.py off                 Turn off (while running)
  python main.py status               Show status
        """
    )
    parser.add_argument(
        'command',
        nargs='?',
        choices=['on', 'off', 'status'],
        help='Control command: on, off, status'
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
        '--log-level',
        default='INFO',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        help='Logging level'
    )

    args = parser.parse_args()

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

    # Set capital
    os.environ['INITIAL_CAPITAL'] = str(args.capital)

    # Override simulate in config
    if args.simulate:
        import yaml
        config_path = Path(args.config)
        if config_path.exists():
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
            config['execution']['simulate'] = True
            with open(config_path, 'w') as f:
                yaml.dump(config, f)
            logger.info("Simulation mode enabled")

    # Create and start CLAWBOT
    logger.info("Starting CLAWBOT...")
    logger.info(f"Config: {args.config}")
    logger.info(f"Capital: ${args.capital:.2f}")
    print("=" * 50)
    print("CLAWBOT 24/7 Control:")
    print("  python main.py on      - Turn on")
    print("  python main.py off     - Turn off")
    print("  python main.py status  - Show status")
    print("=" * 50)

    bot = CLAWBOT(config_path=args.config)

    def signal_handler(sig, frame):
        logger.info("Shutdown signal received")
        bot.running = False

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        bot.start()
    except KeyboardInterrupt:
        logger.info("Shutdown requested")
    except Exception as e:
        logger.error(f"Fatal error: {e}")


if __name__ == '__main__':
    main()
