"""
Telegram Notification Module

Sends trade alerts and status updates to Telegram.
"""

import os
import requests
from typing import Optional, Dict, Any
from datetime import datetime
import threading

from src.utils.logger import setup_logger

logger = setup_logger("CLAWBOT.Telegram")


class TelegramNotifier:
    """
    Telegram notification handler for CLAWBOT.
    """

    def __init__(self, bot_token: str = None, chat_id: str = None):
        """Initialize Telegram notifier."""
        self.bot_token = bot_token or os.getenv('TELEGRAM_BOT_TOKEN', '')
        self.chat_id = chat_id or os.getenv('TELEGRAM_CHAT_ID', '')
        self.enabled = bool(self.bot_token and self.chat_id)

        if self.enabled:
            logger.info(f"Telegram notifications enabled (chat: {self.chat_id})")
        else:
            logger.info("Telegram notifications disabled (no token/chat_id)")

        # Message queue for thread-safe sending
        self._queue = []
        self._lock = threading.Lock()

    def _send_message(self, text: str, parse_mode: str = 'Markdown') -> bool:
        """Send message to Telegram."""
        if not self.enabled:
            return False

        try:
            url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
            data = {
                'chat_id': self.chat_id,
                'text': text,
                'parse_mode': parse_mode
            }
            response = requests.post(url, json=data, timeout=10)
            response.raise_for_status()
            logger.debug(f"Telegram message sent: {text[:50]}...")
            return True
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to send Telegram message: {e}")
            return False

    def send(self, text: str, parse_mode: str = 'Markdown'):
        """Queue a message to be sent."""
        with self._lock:
            self._queue.append((text, parse_mode))

    def process_queue(self):
        """Process queued messages."""
        with self._lock:
            queue = self._queue.copy()
            self._queue.clear()

        for text, parse_mode in queue:
            self._send_message(text, parse_mode)

    # ========== ALERT METHODS ==========

    def alert_trade(self, direction: str, symbol: str, amount: float, entry: float, reason: str):
        """Send trade execution alert."""
        emoji = "🟢" if direction == "LONG" else "🔴"
        text = (
            f"{emoji} *TRADE EXECUTED*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"*Direction:* {direction}\n"
            f"*Symbol:* {symbol}\n"
            f"*Amount:* ${amount:.2f}\n"
            f"*Entry:* {entry:.4f}\n"
            f"*Reason:* {reason}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⏰ {datetime.now().strftime('%H:%M:%S')}"
        )
        self.send(text)

    def alert_signal(self, symbol: str, signal: str, confidence: float, reason: str):
        """Send trading signal alert."""
        text = (
            f"📊 *SIGNAL DETECTED*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"*Symbol:* {symbol}\n"
            f"*Signal:* {signal}\n"
            f"*Confidence:* {confidence:.1%}\n"
            f"*Trigger:* {reason}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⏰ {datetime.now().strftime('%H:%M:%S')}"
        )
        self.send(text)

    def alert_error(self, error: str, context: str = ""):
        """Send error alert."""
        text = (
            f"⚠️ *ERROR ALERT*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"*Error:* {error}\n"
            f"*Context:* {context}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⏰ {datetime.now().strftime('%H:%M:%S')}"
        )
        self.send(text)

    def alert_status(self, status: Dict[str, Any]):
        """Send status update."""
        capital = status.get('capital', 0)
        cycles = status.get('cycle_count', 0)
        is_on = status.get('is_on', False)
        errors = status.get('consecutive_errors', 0)

        emoji = "✅" if is_on else "⏸️"
        text = (
            f"{emoji} *CLAWBOT STATUS*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"*Capital:* ${capital:.2f}\n"
            f"*Cycles:* {cycles}\n"
            f"*State:* {'ON' if is_on else 'OFF'}\n"
            f"*Errors:* {errors}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⏰ {datetime.now().strftime('%H:%M:%S')}"
        )
        self.send(text)

    def alert_health(self, status: str, cycle_count: int):
        """Send health check update."""
        emoji = {
            'running': '🟢',
            'off': '⚪',
            'paused': '🟡',
            'restarting': '🟠',
            'error': '🔴'
        }.get(status, '⚪')

        text = (
            f"{emoji} *HEALTH CHECK*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"*Status:* {status}\n"
            f"*Cycles:* {cycle_count}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⏰ {datetime.now().strftime('%H:%M:%S')}"
        )
        self.send(text)

    def alert_startup(self):
        """Send startup notification."""
        text = (
            f"🚀 *CLAWBOT STARTED*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"Cross-Market Probability Trader\n"
            f"is now online\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⏰ {datetime.now().strftime('%H:%M:%S')}"
        )
        self.send(text)

    def alert_shutdown(self):
        """Send shutdown notification."""
        text = (
            f"🛑 *CLAWBOT STOPPED*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"Trading system shutdown\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⏰ {datetime.now().strftime('%H:%M:%S')}"
        )
        self.send(text)


# Singleton instance
_notifier = None


def get_telegram_notifier() -> TelegramNotifier:
    """Get or create Telegram notifier singleton."""
    global _notifier
    if _notifier is None:
        _notifier = TelegramNotifier()
    return _notifier
