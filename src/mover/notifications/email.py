"""Email notifications using Gmail SMTP."""

import os
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from pathlib import Path
from typing import Optional

import markdown

from ..config import get_settings
from ..storage.models import PublicCall


class EmailNotifier:
    """Email notification sender using Gmail SMTP."""

    def __init__(self):
        """Initialize email notifier."""
        self.settings = get_settings()
        self.smtp_server = "smtp.gmail.com"
        self.port = 465  # SSL

    def send(self, recipients: list[str], calls: list[PublicCall]) -> bool:
        """Send email notification to recipients.
        
        Args:
            recipients: List of email addresses
            calls: List of public calls to include
            
        Returns:
            True if sent successfully, False otherwise
        """
        if not recipients or not calls:
            return False

        if not self.settings.gmail_address or not self.settings.gmail_app_password:
            print("❌ Gmail credentials not configured")
            return False

        try:
            # Create message
            message = MIMEMultipart("alternative")
            message["Subject"] = f"🚨 MOVER: {len(calls)} Nova(s) Chamada(s) Pública(s) Encontrada(s)"
            message["From"] = self.settings.gmail_address
            message["To"] = ", ".join(recipients)

            # Create plain text and HTML versions
            text_content = self._create_text_content(calls)
            html_content = self._create_html_content(calls)

            message.attach(MIMEText(text_content, "plain"))
            message.attach(MIMEText(html_content, "html"))

            # Send email
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(self.smtp_server, self.port, context=context) as server:
                server.login(self.settings.gmail_address, self.settings.gmail_app_password)
                server.sendmail(
                    self.settings.gmail_address,
                    recipients,
                    message.as_string()
                )

            print(f"✅ Email sent to {len(recipients)} recipient(s)")
            return True

        except Exception as e:
            print(f"❌ Error sending email: {e}")
            return False

    def send_report(
        self,
        recipients: list[str],
        report_markdown: str,
        subject: Optional[str] = None,
        attachments: Optional[list[str]] = None,
    ) -> bool:
        """Send a markdown report via email with optional attachments.
        
        Args:
            recipients: List of email addresses
            report_markdown: Report content in Markdown format
            subject: Optional custom subject line
            attachments: Optional list of file paths to attach (e.g., PDFs)
            
        Returns:
            True if sent successfully, False otherwise
        """
        if not recipients or not report_markdown:
            return False

        if not self.settings.gmail_address or not self.settings.gmail_app_password:
            print("❌ Gmail credentials not configured")
            return False

        try:
            # Create message - use mixed for attachments
            message = MIMEMultipart("mixed")
            message["Subject"] = subject or "🚗 MOVER Report"
            message["From"] = self.settings.gmail_address
            message["To"] = ", ".join(recipients)
            
            # Create the body part
            body_part = MIMEMultipart("alternative")

            # Convert markdown to HTML
            html_body = markdown.markdown(
                report_markdown,
                extensions=['tables', 'fenced_code', 'nl2br']
            )
            
            # Wrap in styled HTML template
            html_content = self._wrap_report_html(html_body)

            # Attach both text and HTML versions to body
            body_part.attach(MIMEText(report_markdown, "plain", "utf-8"))
            body_part.attach(MIMEText(html_content, "html", "utf-8"))
            
            # Add body to message
            message.attach(body_part)
            
            # Add file attachments (PDFs, etc.)
            if attachments:
                for file_path in attachments:
                    path = Path(file_path)
                    if path.exists() and path.is_file():
                        try:
                            with open(path, "rb") as f:
                                part = MIMEBase("application", "octet-stream")
                                part.set_payload(f.read())
                            
                            encoders.encode_base64(part)
                            part.add_header(
                                "Content-Disposition",
                                f"attachment; filename= {path.name}",
                            )
                            message.attach(part)
                            print(f"   📎 Attached: {path.name}")
                        except Exception as e:
                            print(f"   ⚠️ Failed to attach {path.name}: {e}")
                    else:
                        print(f"   ⚠️ File not found: {file_path}")

            # Send email
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(self.smtp_server, self.port, context=context) as server:
                server.login(self.settings.gmail_address, self.settings.gmail_app_password)
                server.sendmail(
                    self.settings.gmail_address,
                    recipients,
                    message.as_string()
                )

            attachment_count = len(attachments) if attachments else 0
            print(f"✅ Report email sent to {len(recipients)} recipient(s) with {attachment_count} attachment(s)")
            return True

        except Exception as e:
            print(f"❌ Error sending report email: {e}")
            return False

    def _wrap_report_html(self, body_html: str) -> str:
        """Wrap report HTML in a styled template.
        
        Args:
            body_html: HTML content to wrap
            
        Returns:
            Complete HTML document
        """
        return f"""
        <html>
        <head>
            <style>
                body {{ 
                    font-family: 'Segoe UI', Arial, sans-serif; 
                    line-height: 1.6; 
                    color: #333;
                    max-width: 800px;
                    margin: 0 auto;
                    padding: 20px;
                }}
                h1 {{ color: #0066cc; border-bottom: 2px solid #0066cc; padding-bottom: 10px; }}
                h2 {{ color: #004c99; margin-top: 30px; }}
                h3 {{ color: #003366; }}
                table {{ 
                    border-collapse: collapse; 
                    width: 100%; 
                    margin: 20px 0;
                }}
                th, td {{ 
                    border: 1px solid #ddd; 
                    padding: 12px; 
                    text-align: left; 
                }}
                th {{ 
                    background-color: #0066cc; 
                    color: white; 
                }}
                tr:nth-child(even) {{ background-color: #f9f9f9; }}
                tr:hover {{ background-color: #f5f5f5; }}
                a {{ color: #0066cc; }}
                .alert {{ 
                    background-color: #fff3cd; 
                    border-left: 4px solid #ffc107;
                    padding: 15px;
                    margin: 15px 0;
                }}
                .highlight {{
                    background-color: #e7f3ff;
                    padding: 15px;
                    border-radius: 5px;
                    margin: 15px 0;
                }}
                code {{
                    background-color: #f4f4f4;
                    padding: 2px 6px;
                    border-radius: 3px;
                }}
                pre {{
                    background-color: #f4f4f4;
                    padding: 15px;
                    border-radius: 5px;
                    overflow-x: auto;
                }}
            </style>
        </head>
        <body>
            {body_html}
            <hr>
            <p style="color: #666; font-size: 12px;">
                Este relatório foi gerado automaticamente pelo <strong>MOVER Monitoring Agent</strong>.
            </p>
        </body>
        </html>
        """

    def _create_text_content(self, calls: list[PublicCall]) -> str:
        """Create plain text email content.
        
        Args:
            calls: List of public calls
            
        Returns:
            Plain text content
        """
        lines = [
            "MOVER - Novas Chamadas Públicas Encontradas",
            "=" * 50,
            "",
            f"Total de chamadas: {len(calls)}",
            ""
        ]

        for i, call in enumerate(calls, 1):
            lines.extend([
                f"{i}. [{call.agency}] {call.title}",
                f"   Link: {call.url}",
                ""
            ])
            if call.description:
                lines.append(f"   Descrição: {call.description[:200]}...")
                lines.append("")

        lines.extend([
            "",
            "---",
            "Este é um alerta automático do MOVER Monitoring Agent.",
            "Para mais informações, acesse os links acima."
        ])

        return "\n".join(lines)

    def _create_html_content(self, calls: list[PublicCall]) -> str:
        """Create HTML email content.
        
        Args:
            calls: List of public calls
            
        Returns:
            HTML content
        """
        html_parts = [
            """
            <html>
            <head>
                <style>
                    body { font-family: Arial, sans-serif; line-height: 1.6; color: #333; }
                    .header { background-color: #0066cc; color: white; padding: 20px; text-align: center; }
                    .container { padding: 20px; }
                    .call-item { 
                        border-left: 4px solid #0066cc; 
                        padding: 15px; 
                        margin: 15px 0; 
                        background-color: #f9f9f9;
                    }
                    .agency { 
                        font-weight: bold; 
                        color: #0066cc; 
                        font-size: 14px;
                    }
                    .title { 
                        font-size: 18px; 
                        font-weight: bold; 
                        margin: 5px 0;
                    }
                    .description { 
                        color: #666; 
                        margin: 10px 0; 
                    }
                    .link { 
                        color: #0066cc; 
                        text-decoration: none; 
                    }
                    .footer { 
                        margin-top: 30px; 
                        padding-top: 20px; 
                        border-top: 1px solid #ddd; 
                        color: #666; 
                        font-size: 12px;
                    }
                </style>
            </head>
            <body>
                <div class="header">
                    <h1>🚨 MOVER: Novas Chamadas Públicas</h1>
                </div>
                <div class="container">
            """,
            f"<p><strong>Total de chamadas encontradas:</strong> {len(calls)}</p>"
        ]

        for call in calls:
            date_str = call.published_date.strftime("%d/%m/%Y") if call.published_date else "Data não especificada"
            
            html_parts.append(f"""
                <div class="call-item">
                    <div class="agency">📢 {call.agency}</div>
                    <div class="title">{call.title}</div>
                    <p><strong>🔗 Link:</strong> <a href="{call.url}" class="link">{call.url}</a></p>
                    <p><strong>📅 Data:</strong> {date_str}</p>
            """)
            
            if call.description:
                html_parts.append(f'<div class="description">{call.description[:300]}...</div>')
            
            html_parts.append("</div>")

        html_parts.append("""
                    <div class="footer">
                        <p>Este é um alerta automático do <strong>MOVER Monitoring Agent</strong>.</p>
                        <p>Para mais informações, acesse os links acima.</p>
                    </div>
                </div>
            </body>
            </html>
        """)

        return "".join(html_parts)
