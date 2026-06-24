"""
Email notification service — uses Gmail SMTP.
Handles: completion, failure, and duplicate alert emails.
All sending runs inside Celery workers (sync), so we use smtplib.
"""
from __future__ import annotations

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from pathlib import Path
from loguru import logger

from app.core.config import get_settings

settings = get_settings()


def _build_message(to: str, subject: str, html: str) -> MIMEMultipart:
    # "mixed" (not "alternative") — alternative means "different versions of
    # the same content, render only one," which causes strict clients like
    # Thunderbird to hide PDF attachments entirely, treating them as unused
    # alternate body renderings instead of downloadable files. Gmail's web
    # client is lenient about this and shows them anyway, which masked the
    # bug until tested elsewhere.
    msg = MIMEMultipart("mixed")
    msg["Subject"] = subject
    msg["From"]    = f"{settings.smtp_from_name} <{settings.smtp_email}>"
    msg["To"]      = to
    msg.attach(MIMEText(html, "html"))
    return msg


def _attach_pdf(msg: MIMEMultipart, pdf_path: str, filename: str) -> None:
    path = Path(pdf_path)
    if not path.exists():
        logger.warning(f"[Email] Attachment not found: {pdf_path}")
        return
    part = MIMEBase("application", "octet-stream")
    part.set_payload(path.read_bytes())
    encoders.encode_base64(part)
    part.add_header("Content-Disposition", f'attachment; filename="{filename}"')
    msg.attach(part)


def _send(msg: MIMEMultipart) -> bool:
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as server:
            server.ehlo()
            server.starttls()
            server.login(settings.smtp_email, settings.smtp_password)
            server.sendmail(settings.smtp_email, msg["To"], msg.as_string())
        logger.info(f"[Email] Sent '{msg['Subject']}' → {msg['To']}")
        return True
    except Exception as e:
        logger.error(f"[Email] Send failed: {e}")
        return False


# ── Public functions ──────────────────────────────────────────────────────────

def send_completion_email(
    to: str,
    matter_id: str,
    file_number: str,
    owner_name: str,
    property_address: str,
    county: str,
    lienholders_found: int,
    nfc_pdf_path: str | None = None,
) -> bool:
    """
    Sent to the responsible user when a lien search completes successfully.
    Attaches the NFC PDF if available.
    """
    subject = f"NFC Completed — Matter {file_number}"

    html = f"""
    <html><body style="font-family:Arial,sans-serif;color:#333;max-width:600px;margin:auto">
      <div style="background:#1a3c5e;padding:20px;text-align:center">
        <h2 style="color:#fff;margin:0">POA Title — Search Completed</h2>
      </div>
      <div style="padding:24px;border:1px solid #ddd;border-top:none">
        <p>Hello,</p>
        <p>The Nothing Further Certificate (NFC) search has been completed for the following matter:</p>
        <table style="width:100%;border-collapse:collapse;margin:16px 0">
          <tr style="background:#f5f5f5">
            <td style="padding:10px;font-weight:bold;width:40%">Matter ID</td>
            <td style="padding:10px">{file_number}</td>
          </tr>
          <tr>
            <td style="padding:10px;font-weight:bold">Firm File Number</td>
            <td style="padding:10px">{matter_id}</td>
          </tr>
          <tr style="background:#f5f5f5">
            <td style="padding:10px;font-weight:bold">Owner</td>
            <td style="padding:10px">{owner_name}</td>
          </tr>
          <tr>
            <td style="padding:10px;font-weight:bold">Property</td>
            <td style="padding:10px">{property_address}</td>
          </tr>
          <tr style="background:#f5f5f5">
            <td style="padding:10px;font-weight:bold">County</td>
            <td style="padding:10px">{county} County, Texas</td>
          </tr>
          <tr>
            <td style="padding:10px;font-weight:bold">Lienholders Found</td>
            <td style="padding:10px">{lienholders_found}</td>
          </tr>
        </table>
        <p>The NFC PDF is attached to this email. Please log in to AppLega and manually
        process the <strong>"Receipt of Nothing Further Certificate"</strong> action on Matter {file_number}.</p>
        <p style="color:#888;font-size:12px">This is an automated notification from POA Title.</p>
      </div>
    </body></html>
    """

    msg = _build_message(to, subject, html)
    if nfc_pdf_path:
        _attach_pdf(msg, nfc_pdf_path, f"NFC_{file_number}.pdf")

    return _send(msg)


def send_failure_email(
    to: str,
    matter_id: str,
    file_number: str,
    owner_name: str,
    property_address: str,
    county: str,
    error_reason: str,
    attempt_number: int,
    max_attempts: int,
) -> bool:
    """
    Sent to responsible user when all retry attempts are exhausted.
    Per Annie: user must re-run the search manually.
    """
    subject = f"NFC Search Failed — Matter {file_number}"

    html = f"""
    <html><body style="font-family:Arial,sans-serif;color:#333;max-width:600px;margin:auto">
      <div style="background:#c0392b;padding:20px;text-align:center">
        <h2 style="color:#fff;margin:0">POA Title — Search Failed</h2>
      </div>
      <div style="padding:24px;border:1px solid #ddd;border-top:none">
        <p>Hello,</p>
        <p>The NFC search for the following matter has failed after {max_attempts} attempts
        and requires your attention:</p>
        <table style="width:100%;border-collapse:collapse;margin:16px 0">
          <tr style="background:#f5f5f5">
            <td style="padding:10px;font-weight:bold;width:40%">Matter ID</td>
            <td style="padding:10px">{file_number}</td>
          </tr>
          <tr>
            <td style="padding:10px;font-weight:bold">Firm File Number</td>
            <td style="padding:10px">{matter_id}</td>
          </tr>
          <tr style="background:#f5f5f5">
            <td style="padding:10px;font-weight:bold">Owner</td>
            <td style="padding:10px">{owner_name}</td>
          </tr>
          <tr>
            <td style="padding:10px;font-weight:bold">Property</td>
            <td style="padding:10px">{property_address}</td>
          </tr>
          <tr style="background:#f5f5f5">
            <td style="padding:10px;font-weight:bold">County</td>
            <td style="padding:10px">{county} County, Texas</td>
          </tr>
          <tr>
            <td style="padding:10px;font-weight:bold;color:#c0392b">Failure Reason</td>
            <td style="padding:10px;color:#c0392b">{error_reason}</td>
          </tr>
          <tr style="background:#f5f5f5">
            <td style="padding:10px;font-weight:bold">Attempts Made</td>
            <td style="padding:10px">{attempt_number} of {max_attempts}</td>
          </tr>
        </table>
        <div style="background:#fff3cd;border:1px solid #ffc107;padding:12px;border-radius:4px;margin:16px 0">
          <strong>Action Required:</strong> Please re-submit the NFC request for Matter {file_number}
          in AppLega. You will <strong>not be charged</strong> for this failed attempt.
        </div>
        <p style="color:#888;font-size:12px">This is an automated notification from POA Title.</p>
      </div>
    </body></html>
    """

    msg = _build_message(to, subject, html)
    return _send(msg)


def send_duplicate_alert_email(
    to: str,
    matter_id: str,
    file_number: str,
    owner_name: str,
    property_address: str,
    county: str,
    existing_status: str,
) -> bool:
    """
    Sent when the same matter_id is submitted more than once.
    Per Annie: alert responsible user, do not process duplicate.
    """
    subject = f"Duplicate NFC Request — Matter {file_number}"

    html = f"""
    <html><body style="font-family:Arial,sans-serif;color:#333;max-width:600px;margin:auto">
      <div style="background:#e67e22;padding:20px;text-align:center">
        <h2 style="color:#fff;margin:0">POA Title — Duplicate Request Detected</h2>
      </div>
      <div style="padding:24px;border:1px solid #ddd;border-top:none">
        <p>Hello,</p>
        <p>A duplicate NFC request was received for the following matter. The new request
        has been <strong>blocked</strong> because a search is already on file:</p>
        <table style="width:100%;border-collapse:collapse;margin:16px 0">
          <tr style="background:#f5f5f5">
            <td style="padding:10px;font-weight:bold;width:40%">Matter ID</td>
            <td style="padding:10px">{file_number}</td>
          </tr>
          <tr>
            <td style="padding:10px;font-weight:bold">Firm File Number</td>
            <td style="padding:10px">{matter_id}</td>
          </tr>
          <tr style="background:#f5f5f5">
            <td style="padding:10px;font-weight:bold">Owner</td>
            <td style="padding:10px">{owner_name}</td>
          </tr>
          <tr>
            <td style="padding:10px;font-weight:bold">Property</td>
            <td style="padding:10px">{property_address}</td>
          </tr>
          <tr style="background:#f5f5f5">
            <td style="padding:10px;font-weight:bold">County</td>
            <td style="padding:10px">{county} County, Texas</td>
          </tr>
          <tr>
            <td style="padding:10px;font-weight:bold">Existing Search Status</td>
            <td style="padding:10px">{existing_status}</td>
          </tr>
        </table>
        <p>If the existing search has <strong>failed</strong>, you may re-submit the request
        and a new search will be started. For all other statuses, no action is needed.</p>
        <p style="color:#888;font-size:12px">This is an automated notification from POA Title.</p>
      </div>
    </body></html>
    """

    msg = _build_message(to, subject, html)
    return _send(msg)


def send_applega_document_email(
    matter_id: str,
    pdf_paths: list[dict],
    applega_alias: str | None = None,
    file_number: str | None = None,
) -> bool:
    """
    Sends NFC + deed documents to Applega via email.
    Subject must be [matter_id] — required by Chris/Applega for parsing.
    NOTE: matter_id here is the webhook payload's matter_id field, used as-is
    in the subject bracket per Applega's parsing requirement — do not change
    this without confirming with Chris, even though it is the firm's file
    number rather than the true Applega matter ID (file_number is that).
    applega_alias defaults to settings.applega_document_email (temp: ykamit@teqmavens.com).
    Update APPLEGA_DOCUMENT_EMAIL in .env when Chris provides the real address.

    pdf_paths: list of {"path": str, "filename": str}
    """
    to = applega_alias or settings.applega_document_email
    subject = f"[{matter_id}]"

    html = f"""
    <html><body style="font-family:Arial,sans-serif">
      <p>Please find attached the documents for Matter ID: <strong>{file_number or matter_id}</strong></p>
      <p>Documents included:</p>
      <ul>
        {"".join(f"<li>{p['filename']}</li>" for p in pdf_paths)}
      </ul>
    </body></html>
    """

    msg = _build_message(to, subject, html)
    for pdf in pdf_paths:
        _attach_pdf(msg, pdf["path"], pdf["filename"])

    return _send(msg)
