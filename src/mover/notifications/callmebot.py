"""WhatsApp notifications using CallMeBot API (free, works in Brazil)."""

import httpx
import urllib.parse
from typing import Optional

from ..config import get_settings


class CallMeBotNotifier:
    """WhatsApp notification sender using CallMeBot API.
    
    Free tier: 25 messages/day, works in Brazil!
    Setup: Send "I allow callmebot to send me messages" to +34 644 51 95 23
    """

    def __init__(self):
        """Initialize CallMeBot notifier."""
        self.settings = get_settings()
        self.base_url = "https://api.callmebot.com/whatsapp.php"

    def send(self, phone: str, apikey: str, message: str) -> bool:
        """Send WhatsApp message via CallMeBot.
        
        Args:
            phone: Phone number with country code (e.g., 5511999999999)
            apikey: CallMeBot API key for this phone
            message: Message text to send
            
        Returns:
            True if sent successfully, False otherwise
        """
        if not phone or not apikey or not message:
            return False

        try:
            # URL encode the message
            encoded_message = urllib.parse.quote(message)
            
            # Clean phone number (remove + and spaces)
            clean_phone = phone.replace("+", "").replace(" ", "").replace("-", "")
            
            url = f"{self.base_url}?phone={clean_phone}&text={encoded_message}&apikey={apikey}"
            
            response = httpx.get(url, timeout=30.0)
            
            if response.status_code == 200:
                response_text = response.text.lower()
                if "message queued" in response_text or "success" in response_text:
                    print(f"   ✅ WhatsApp (CallMeBot) sent to +{clean_phone}")
                    return True
                elif "apikey is invalid" in response_text:
                    print(f"   ❌ CallMeBot API key invalid for +{clean_phone}")
                    return False
                else:
                    print(f"   ⚠️ CallMeBot response: {response.text}")
                    return True  # Assume success if 200
            else:
                print(f"   ❌ CallMeBot HTTP {response.status_code}: {response.text}")
                return False
                
        except Exception as e:
            print(f"   ❌ CallMeBot error: {e}")
            return False

    def send_to_recipients(self, recipients: list[dict], message: str) -> bool:
        """Send message to multiple CallMeBot recipients.
        
        Args:
            recipients: List of dicts with 'phone' and 'apikey'
            message: Message text to send
            
        Returns:
            True if all sent successfully
        """
        if not recipients or not message:
            return False

        # Truncate message if too long (WhatsApp limit ~4096 chars)
        if len(message) > 4000:
            message = message[:3950] + "\n\n... (ver email completo)"

        success_count = 0
        for recipient in recipients:
            phone = recipient.get("phone", "")
            apikey = recipient.get("apikey", "")
            
            if phone and apikey:
                if self.send(phone, apikey, message):
                    success_count += 1
            else:
                print(f"   ⚠️ Missing phone or apikey for recipient")

        return success_count == len(recipients)
