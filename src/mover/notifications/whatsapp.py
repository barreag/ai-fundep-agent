"""WhatsApp notifications using Twilio."""

from twilio.rest import Client
from typing import Optional

from ..config import get_settings
from ..storage.models import PublicCall


class WhatsAppNotifier:
    """WhatsApp notification sender using Twilio Sandbox."""

    def __init__(self):
        """Initialize WhatsApp notifier."""
        self.settings = get_settings()
        self.client: Optional[Client] = None
        
        if self.settings.twilio_account_sid and self.settings.twilio_auth_token:
            self.client = Client(
                self.settings.twilio_account_sid,
                self.settings.twilio_auth_token
            )

    def send(self, recipients: list[str], calls: list[PublicCall]) -> bool:
        """Send WhatsApp notifications to recipients.
        
        Args:
            recipients: List of phone numbers in E.164 format (+5511999999999)
            calls: List of public calls to include
            
        Returns:
            True if sent successfully to at least one recipient, False otherwise
        """
        if not recipients or not calls:
            return False

        if not self.client:
            print("❌ Twilio credentials not configured")
            return False

        success_count = 0
        
        # Format message
        message_body = self._create_message(calls)
        
        # Twilio has a 1600 character limit for WhatsApp
        if len(message_body) > 1600:
            message_body = message_body[:1590] + "\n... (ver email para detalhes completos)"

        for recipient in recipients:
            try:
                # Ensure number is in E.164 format
                if not recipient.startswith("+"):
                    recipient = f"+{recipient}"
                
                # Send message
                message = self.client.messages.create(
                    from_=self.settings.twilio_whatsapp_from,
                    to=f"whatsapp:{recipient}",
                    body=message_body
                )
                
                print(f"✅ WhatsApp sent to {recipient} (SID: {message.sid})")
                success_count += 1

            except Exception as e:
                print(f"❌ Error sending WhatsApp to {recipient}: {e}")

        return success_count > 0

    def _create_message(self, calls: list[PublicCall]) -> str:
        """Create WhatsApp message content.
        
        Args:
            calls: List of public calls
            
        Returns:
            Message text
        """
        lines = [
            "🚨 *MOVER: Novas Chamadas Públicas*",
            "",
            f"📊 Total: {len(calls)} chamada(s)",
            ""
        ]

        for i, call in enumerate(calls, 1):
            date_str = call.published_date.strftime("%d/%m/%Y") if call.published_date else "Data não especificada"
            
            lines.extend([
                f"*{i}. [{call.agency}]*",
                f"📋 {call.title}",
                f"📅 {date_str}",
                f"🔗 {call.url}",
                ""
            ])
            
            # Limit items to avoid exceeding message length
            if i >= 5:
                remaining = len(calls) - i
                if remaining > 0:
                    lines.append(f"... e mais {remaining} chamada(s).")
                    lines.append("(Ver email para lista completa)")
                break

        lines.extend([
            "",
            "_Alerta automático do MOVER Monitoring Agent_"
        ])

        return "\n".join(lines)

    def send_text(self, recipients: list[str], message: str) -> bool:
        """Send a simple text message via WhatsApp.
        
        Args:
            recipients: List of phone numbers in E.164 format (+5511999999999)
            message: Text message to send
            
        Returns:
            True if sent successfully to at least one recipient, False otherwise
        """
        if not recipients or not message:
            return False

        if not self.client:
            print("❌ Twilio credentials not configured")
            return False

        success_count = 0
        
        # Twilio has a 1600 character limit for WhatsApp
        if len(message) > 1600:
            message = message[:1590] + "\n... (ver email)"

        for recipient in recipients:
            try:
                # Ensure number is in E.164 format
                if not recipient.startswith("+"):
                    recipient = f"+{recipient}"
                
                # Send message
                msg = self.client.messages.create(
                    from_=self.settings.twilio_whatsapp_from,
                    to=f"whatsapp:{recipient}",
                    body=message
                )
                
                print(f"   ✅ WhatsApp sent to {recipient} (SID: {msg.sid})")
                success_count += 1

            except Exception as e:
                print(f"   ❌ Error sending WhatsApp to {recipient}: {e}")

        return success_count > 0
