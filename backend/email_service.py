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
    notification = EmailNotification(
        order_id=order.id,
        recipient=order.client_email,
        subject=subject,
        body=body,
        status="dry_run" if not SMTP_EMAIL or not SMTP_APP_PASSWORD else "pending",
    )
    db.add(notification)
    db.flush()

    if not SMTP_EMAIL or not SMTP_APP_PASSWORD:
        logger.info("SMTP not configured; email dry-run for %s to %s:\n%s", order.id, order.client_email, body)
        db.commit()
        db.refresh(notification)
        return notification

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = SMTP_EMAIL
    message["To"] = order.client_email
    message.set_content(body)
    try:
        if SMTP_PORT == 465:
            with smtplib.SMTP_SSL("smtp.gmail.com", SMTP_PORT, timeout=15, context=ssl.create_default_context()) as server:
                server.login(SMTP_EMAIL, SMTP_APP_PASSWORD)
                server.send_message(message)
        else:
            with smtplib.SMTP("smtp.gmail.com", SMTP_PORT, timeout=15) as server:
                server.ehlo()
                server.starttls(context=ssl.create_default_context())
                server.ehlo()
                server.login(SMTP_EMAIL, SMTP_APP_PASSWORD)
                server.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        notification.status = "failed"
        notification.error = str(exc)[:1000]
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
        f"Track your order securely: {link}\n\n"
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
        f"View the live progress timeline: {link}\n\n"
        "Shiva Shakthi Engineering Works | +91 99009 97849"
    )
    return subject, body

