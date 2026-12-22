"""Unified notification dispatcher for distribution lists."""

import json
import os
from pathlib import Path
from typing import Optional

from .email import EmailNotifier
from .whatsapp import WhatsAppNotifier
from .telegram import TelegramNotifier
from .callmebot import CallMeBotNotifier
from ..storage.models import PublicCall
from ..config import get_settings


class Notifier:
    """Unified notification dispatcher for email, WhatsApp, Telegram, and CallMeBot."""

    def __init__(self, recipients_file: Optional[Path] = None):
        """Initialize notifier with recipients.
        
        Args:
            recipients_file: Path to recipients.json file
        """
        self.settings = get_settings()
        self.email_notifier = EmailNotifier()
        self.whatsapp_notifier = WhatsAppNotifier()
        self.telegram_notifier = TelegramNotifier()
        self.callmebot_notifier = CallMeBotNotifier()
        
        # Load recipients
        if recipients_file is None:
            recipients_file = self.settings.data_dir / "recipients.json"
        
        self.recipients = self._load_recipients(recipients_file)

    def _load_recipients(self, file_path: Path) -> dict:
        """Load recipients from JSON file.
        
        Args:
            file_path: Path to recipients.json
            
        Returns:
            Dictionary with 'emails', 'whatsapp', 'telegram', and 'callmebot' lists
        """
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                recipients = {
                    "emails": data.get("emails", []),
                    "whatsapp": data.get("whatsapp", []),
                    "telegram": data.get("telegram", []),
                    "callmebot": data.get("callmebot", []),
                }
            return self._apply_env_recipients(recipients)
        except Exception as e:
            print(f"⚠️  Warning: Could not load recipients file: {e}")
            recipients = {"emails": [], "whatsapp": [], "telegram": [], "callmebot": []}
        return self._apply_env_recipients(recipients)

    @staticmethod
    def _split_env(name: str) -> list[str]:
        """Split a comma-separated environment variable into a clean list."""
        return [item.strip() for item in os.getenv(name, "").split(",") if item.strip()]

    def _apply_env_recipients(self, recipients: dict) -> dict:
        """Fill empty recipient lists from environment variables / GitHub secrets.

        RECIPIENT_EMAILS     comma-separated e-mail addresses
        TELEGRAM_CHAT_ID     comma-separated Telegram chat IDs
        CALLMEBOT_PHONE      WhatsApp number (country code, no '+')
        CALLMEBOT_APIKEY     CallMeBot API key for that number
        """
        if not recipients.get("emails"):
            recipients["emails"] = self._split_env("RECIPIENT_EMAILS")
        if not recipients.get("telegram"):
            recipients["telegram"] = self._split_env("TELEGRAM_CHAT_ID")
        if not recipients.get("callmebot"):
            phone = os.getenv("CALLMEBOT_PHONE", "").strip()
            apikey = os.getenv("CALLMEBOT_APIKEY", "").strip()
            if phone and apikey:
                recipients["callmebot"] = [{"phone": phone, "apikey": apikey}]
        recipients.setdefault("whatsapp", [])
        return recipients

    def send_notifications(self, calls: list[PublicCall]) -> tuple[bool, bool]:
        """Send notifications via all channels.
        
        Args:
            calls: List of public calls to notify about
            
        Returns:
            Tuple of (email_success, whatsapp_success)
        """
        if not calls:
            print("ℹ️  No calls to notify about")
            return False, False

        print(f"\n📤 Sending notifications for {len(calls)} new call(s)...")
        
        # Send email notifications
        email_success = False
        if self.recipients["emails"]:
            print(f"📧 Sending email to {len(self.recipients['emails'])} recipient(s)...")
            email_success = self.email_notifier.send(
                self.recipients["emails"],
                calls
            )
        else:
            print("⚠️  No email recipients configured")

        # Send WhatsApp notifications
        whatsapp_success = False
        if self.recipients["whatsapp"]:
            print(f"📱 Sending WhatsApp to {len(self.recipients['whatsapp'])} recipient(s)...")
            whatsapp_success = self.whatsapp_notifier.send(
                self.recipients["whatsapp"],
                calls
            )
        else:
            print("⚠️  No WhatsApp recipients configured")

        return email_success, whatsapp_success

    def validate_configuration(self) -> tuple[bool, list[str]]:
        """Validate notification configuration.
        
        Returns:
            Tuple of (is_valid, missing_or_issues)
        """
        issues = []
        
        # Check credentials
        is_valid, missing = self.settings.validate_notification_config()
        issues.extend(missing)
        
        # Check recipients
        if not self.recipients["emails"] and not self.recipients["whatsapp"]:
            issues.append("No recipients configured")
        
        return len(issues) == 0, issues
