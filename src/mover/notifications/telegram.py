"""Telegram notifications using Bot API."""

import httpx
from typing import Optional

from ..config import get_settings


class TelegramNotifier:
    """Telegram notification sender using Bot API."""

    def __init__(self):
        """Initialize Telegram notifier."""
        self.settings = get_settings()
        self.base_url = f"https://api.telegram.org/bot{self.settings.telegram_bot_token}"

    def send(self, chat_ids: list[str], message: str) -> bool:
        """Send message to multiple Telegram chat IDs.
        
        Args:
            chat_ids: List of Telegram chat IDs
            message: Message text (supports Markdown)
            
        Returns:
            True if all sent successfully, False otherwise
        """
        if not chat_ids or not message:
            return False

        if not self.settings.telegram_bot_token:
            print("❌ Telegram bot token not configured")
            return False

        success_count = 0
        
        for chat_id in chat_ids:
            try:
                response = httpx.post(
                    f"{self.base_url}/sendMessage",
                    json={
                        "chat_id": chat_id,
                        "text": message,
                        "parse_mode": "Markdown",
                        "disable_web_page_preview": True,
                    },
                    timeout=30.0,
                )
                
                if response.status_code == 200:
                    result = response.json()
                    if result.get("ok"):
                        print(f"   ✅ Telegram sent to {chat_id}")
                        success_count += 1
                    else:
                        print(f"   ❌ Telegram API error for {chat_id}: {result}")
                else:
                    print(f"   ❌ Telegram HTTP {response.status_code} for {chat_id}")
                    
            except Exception as e:
                print(f"   ❌ Telegram error for {chat_id}: {e}")

        return success_count == len(chat_ids)

    def send_report(
        self,
        chat_ids: list[str],
        report_markdown: str,
        condensed: bool = True,
    ) -> bool:
        """Send a report via Telegram.
        
        Args:
            chat_ids: List of Telegram chat IDs
            report_markdown: Report content in Markdown format
            condensed: If True, send condensed version (Telegram has 4096 char limit)
            
        Returns:
            True if sent successfully, False otherwise
        """
        if not chat_ids or not report_markdown:
            return False

        # Telegram message limit is 4096 characters
        max_length = 4000
        
        if len(report_markdown) > max_length:
            # Truncate with ellipsis
            message = report_markdown[:max_length] + "\n\n_... (ver email para relatório completo)_"
        else:
            message = report_markdown

        return self.send(chat_ids, message)

    def test_connection(self) -> bool:
        """Test if the bot token is valid.
        
        Returns:
            True if connection successful
        """
        if not self.settings.telegram_bot_token:
            return False
            
        try:
            response = httpx.get(f"{self.base_url}/getMe", timeout=10.0)
            if response.status_code == 200:
                result = response.json()
                if result.get("ok"):
                    bot_name = result["result"].get("username", "Unknown")
                    print(f"✅ Telegram bot connected: @{bot_name}")
                    return True
            return False
        except Exception as e:
            print(f"❌ Telegram connection test failed: {e}")
            return False
