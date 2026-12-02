import os
import socket
import ssl
import smtplib
import requests
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

# Cache resolved IPv4 at module import time (BEFORE WeasyPrint alters container DNS)
_CACHED_SMTP_IP = None
try:
    _CACHED_SMTP_IP = socket.gethostbyname("://gmail.com")
except Exception:
    _CACHED_SMTP_IP = None


def _resolve_smtp_ipv4(hostname: str = "://gmail.com") -> str:
    """Resolves SMTP IPv4 address via standard DNS with a DNS-over-HTTPS fallback."""
    global _CACHED_SMTP_IP
    if _CACHED_SMTP_IP:
        return _CACHED_SMTP_IP

    try:
        ip = socket.gethostbyname(hostname)
        if ip:
            _CACHED_SMTP_IP = ip
            return ip
    except Exception:
        pass

    doh_endpoints = [
        ("https://1.1.1", {"Accept": "application/dns-json"}),
        ("https://8.8.8", {"Accept": "application/dns-json"}),
    ]
    for url, headers in doh_endpoints:
        try:
            resp = requests.get(
                url,
                params={"name": hostname, "type": "A"},
                headers=headers,
                timeout=8,
            )
            if resp.status_code == 200 and resp.text.strip():
                for ans in resp.json().get("Answer", []):
                    if ans.get("type") == 1 and ans.get("data"):
                        _CACHED_SMTP_IP = ans["data"]
                        return _CACHED_SMTP_IP
        except Exception:
            continue

    raise ConnectionError(f"Unable to resolve IPv4 address for {hostname}")
def send_bulk_report_emails(
    email_sender,
    app_password,
    recipient_input,
    subject,
    body,
    attachment_path=None,
    pdf_bytes=None,
    attachment_filename="WORLDX_Market_Report.pdf"
):
    """
    Self-contained email sender using startup IPv4 cache / DNS-over-HTTPS + SMTP_SSL (port 465),
    supporting both file paths and in-memory PDF bytes while delivering to all recipients.
    """
    recipient_list = [email.strip() for email in recipient_input.split(",") if email.strip()]
    if not recipient_list:
        raise ValueError("Please provide at least one valid recipient address destination.")

    msg = MIMEMultipart()
    msg["From"] = email_sender
    msg["To"] = email_sender
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    # Attach from in-memory bytes if provided, otherwise fall back to file path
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

    smtp_host = "://gmail.com"
    smtp_ip = _resolve_smtp_ipv4(smtp_host)

    context = ssl.create_default_context()
    raw_sock = socket.create_connection((smtp_ip, 465), timeout=20)
    ssl_sock = context.wrap_socket(raw_sock, server_hostname=smtp_host)

    server = smtplib.SMTP_SSL(timeout=20)
    server.sock = ssl_sock
    server.file = ssl_sock.makefile("rb")
    code, resp = server.getreply()
    if code != 220:
        ssl_sock.close()
        raise smtplib.SMTPConnectError(code, resp)

    try:
        server.ehlo()
        server.login(email_sender, app_password)
        server.sendmail(email_sender, recipient_list, msg.as_string())
    finally:
        try:
            server.quit()
        except Exception:
            pass

    return len(recipient_list)
