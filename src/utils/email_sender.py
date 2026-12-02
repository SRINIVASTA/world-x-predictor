import os
import smtplib
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


class EnterpriseEmailService:
    """SMTP Pipeline supporting multi-part payloads for secure document distribution."""

    @staticmethod
    def send_report(
        recipient_string: str,
        attachment_path: str = None,
        sender_email: str = "",
        app_password: str = "",
        subject: str = None,
        body: str = None,
        pdf_bytes: bytes = None,
        attachment_filename: str = "WORLDX_Market_Report.pdf",
    ) -> int:
        if not pdf_bytes and (not attachment_path or not os.path.exists(attachment_path)):
            raise FileNotFoundError(f"Attachment target missing: {attachment_path}")

        recipient_list = [email.strip() for email in recipient_string.split(",") if email.strip()]
        if not recipient_list:
            raise ValueError("No valid recipient email addresses found.")

        email_subject = subject or "Automated Executive Briefing: WORLD-X Market Matrix"
        email_body = body or "Team,\n\nPlease find attached the automated WORLD-X market intelligence report."

        msg = MIMEMultipart()
        msg["From"] = sender_email
        msg["To"] = sender_email
        msg["Subject"] = email_subject

        msg.attach(MIMEText(email_body, "plain"))

        if pdf_bytes:
            part = MIMEApplication(pdf_bytes, Name=attachment_filename)
            part["Content-Disposition"] = f'attachment; filename="{attachment_filename}"'
            msg.attach(part)
        elif attachment_path and os.path.exists(attachment_path):
            filename = os.path.basename(attachment_path)
            with open(attachment_path, "rb") as f:
                part = MIMEApplication(f.read(), Name=filename)
                part["Content-Disposition"] = f'attachment; filename="{filename}"'
                msg.attach(part)

        server = smtplib.SMTP("smtp.gmail.com", 587, timeout=20)
        try:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(sender_email, app_password)
            server.sendmail(sender_email, recipient_list, msg.as_string())
        finally:
            try:
                server.quit()
            except Exception:
                pass

        return len(recipient_list)


def send_bulk_report_emails(
    email_sender,
    app_password,
    recipient_input,
    subject,
    body,
    attachment_path=None,
    pdf_bytes=None,
    attachment_filename="WORLDX_Market_Report.pdf",
):
    """Backward-compatible wrapper routing directly into EnterpriseEmailService.send_report."""
    return EnterpriseEmailService.send_report(
        recipient_string=recipient_input,
        attachment_path=attachment_path,
        sender_email=email_sender,
        app_password=app_password,
        subject=subject,
        body=body,
        pdf_bytes=pdf_bytes,
        attachment_filename=attachment_filename,
    )
