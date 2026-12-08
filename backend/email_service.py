import logging
import smtplib
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage

from sqlalchemy.orm import Session

from .models import EmailNotification, Order
from .settings import APP_BASE_URL, SMTP_APP_PASSWORD, SMTP_EMAIL, SMTP_PORT

logger = logging.getLogger(__name__)


def send_order_email(db: Session, order: Order, subject: str, body: str) -> EmailNotification:
    smtp_password = "".join(SMTP_APP_PASSWORD.split())
    smtp_configured = bool(SMTP_EMAIL and smtp_password)
    notification = EmailNotification(
        order_id=order.id,
        recipient=order.client_email,
        subject=subject,
        body=body,
        status="pending" if smtp_configured else "dry_run",
    )
    db.add(notification)
    db.flush()

    if not smtp_configured:
        logger.info("SMTP not configured; email dry-run for %s to %s:\n%s", order.id, order.client_email, body)
        db.commit()
        db.refresh(notification)
        return notification

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = SMTP_EMAIL
    message["To"] = order.client_email
    message.set_content(body)
    smtp_stage = "connecting to Gmail"
    try:
        for attempt in range(2):
            smtp_stage = "connecting to Gmail"
            try:
                if SMTP_PORT == 465:
                    with smtplib.SMTP_SSL("smtp.gmail.com", SMTP_PORT, timeout=15, context=ssl.create_default_context()) as server:
                        smtp_stage = "authenticating"
                        server.login(SMTP_EMAIL, smtp_password)
                        smtp_stage = "sending message"
                        server.send_message(message)
                else:
                    with smtplib.SMTP("smtp.gmail.com", SMTP_PORT, timeout=15) as server:
                        smtp_stage = "negotiating STARTTLS"
                        server.ehlo()
                        server.starttls(context=ssl.create_default_context())
                        server.ehlo()
                        smtp_stage = "authenticating"
                        server.login(SMTP_EMAIL, smtp_password)
                        smtp_stage = "sending message"
                        server.send_message(message)
            except smtplib.SMTPServerDisconnected:
                if attempt == 0 and smtp_stage != "sending message":
                    logger.warning("SMTP server disconnected during %s for order %s; retrying once", smtp_stage, order.id)
                    continue
                raise
            break
    except (OSError, smtplib.SMTPException) as exc:
        notification.status = "failed"
        notification.error = f"{smtp_stage}: {exc}"[:1000]
        logger.exception("Email delivery failed for order %s", order.id)
    else:
        notification.status = "sent"
        notification.sent_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(notification)
    return notification


def confirmation_email(order: Order) -> tuple[str, str]:
    link = f"{APP_BASE_URL}/track/{order.tracking_token}"
    subject = f"Order {order.id} confirmed | Shiva Shakthi Engineering Works"
    body = (
        f"Hello {order.client_name},\n\n"
        "Your fabrication order has been updated.\n"
        f"Order ID: {order.id}\n"
        f"Fabrication category: {order.category}\n"
        f"Updated stage: {order.stage}\n"
        "Progress remarks: Order confirmed. Measurement scheduling is underway.\n"
        f"Material: {order.material_specs}\n"
        f"Dimensions: {order.dimensions}\n"
        f"Estimated completion date: {order.estimated_completion_date:%d %b %Y}\n\n"
        
        "Shiva Shakthi Engineering Works\n"
        "Kaggadasapura, C. V. Raman Nagar, Bengaluru - 560093\n"
        "D. Lakshmanan | +91 99009 97849"
    )
    return subject, body


def progress_email(order: Order, note: str) -> tuple[str, str]:
    link = f"{APP_BASE_URL}/track/{order.tracking_token}"
    subject = f"Order {order.id} progress update: {order.stage}"
    body = (
        f"Hello {order.client_name},\n\n"
        "Your fabrication order has been updated.\n"
        f"Order ID: {order.id}\n"
        f"Fabrication category: {order.category}\n"
        f"Updated stage: {order.stage}\n"
        f"Progress remarks: {note or 'Your order has moved to the next stage.'}\n"
        f"Estimated completion date: {order.estimated_completion_date:%d %b %Y}\n\n"
        
        "Shiva Shakthi Engineering Works | +91 99009 97849"
    )
    return subject, body

