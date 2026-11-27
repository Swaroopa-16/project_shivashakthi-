import secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import EmailNotification, Order, ProgressUpdate
from .workflow import STAGES


def seed_demo_data(db: Session) -> None:
    if db.scalar(select(func.count()).select_from(Order)):
        return

    today = date.today()
    samples = [
        {
            "id": "SSW-2026-0001", "client_name": "Ananya Rao", "client_email": "ananya.rao@example.com",
            "client_phone": "+91 98450 11223", "site_address": "No. 18, 3rd Cross, Kaggadasapura, Bengaluru - 560093",
            "category": "Rolling Shutters", "material_specs": "Galvanized MS, 18 gauge, motor-ready",
            "dimensions": "3200 mm W × 2400 mm H", "quoted_amount": Decimal("68500.00"),
            "estimated_completion_date": today + timedelta(days=8),
            "warranty_start_date": today + timedelta(days=8), "warranty_duration_months": 24, "stage_index": 2,
        },
        {
            "id": "SSW-2026-0002", "client_name": "R. Prakash", "client_email": "prakash.r@example.com",
            "client_phone": "+91 98451 20456", "site_address": "42, 5th Main, C. V. Raman Nagar, Bengaluru - 560093",
            "category": "S.S. Works", "material_specs": "SS 304 satin finish, 50 mm round tube",
            "dimensions": "12 running ft, 900 mm height", "quoted_amount": Decimal("42800.00"),
            "estimated_completion_date": today + timedelta(days=3),
            "warranty_start_date": today + timedelta(days=3), "warranty_duration_months": 12, "stage_index": 5,
        },
        {
            "id": "SSW-2026-0003", "client_name": "Meera Nair", "client_email": "meera.nair@example.com",
            "client_phone": "+91 99001 34210", "site_address": "7, Alpine Eco Road, Doddanekkundi, Bengaluru - 560037",
            "category": "Collapsible Gates", "material_specs": "Mild steel, 12 mm solid flats, red oxide primer",
            "dimensions": "1500 mm W × 2100 mm H", "quoted_amount": Decimal("31900.00"),
            "estimated_completion_date": today + timedelta(days=12),
            "warranty_start_date": today + timedelta(days=12), "warranty_duration_months": 18, "stage_index": 3,
        },
        {
            "id": "SSW-2026-0004", "client_name": "Sandeep Kulkarni", "client_email": "sandeep.k@example.com",
            "client_phone": "+91 98860 45671", "site_address": "105, 2nd Stage, Indiranagar, Bengaluru - 560038",
            "category": "Steel Windows", "material_specs": "MS box section, powder-coated charcoal grey",
            "dimensions": "3 windows, each 1200 mm W × 1500 mm H", "quoted_amount": Decimal("54600.00"),
            "estimated_completion_date": today - timedelta(days=420),
            "warranty_start_date": today - timedelta(days=420), "warranty_duration_months": 12, "stage_index": 6,
        },
    ]

    for sample in samples:
        stage_index = sample.pop("stage_index")
        if stage_index == len(STAGES) - 1:
            completed_at = datetime.combine(
                sample["estimated_completion_date"], datetime.min.time(), tzinfo=timezone.utc
            )
            created_at = completed_at - timedelta(days=stage_index * 2)
            updated_at = completed_at
        else:
            created_at = datetime.now(timezone.utc) - timedelta(days=stage_index * 2 + 1)
            updated_at = created_at + timedelta(days=stage_index * 2)
        order = Order(
            **sample,
            stage=STAGES[stage_index],
            tracking_token=secrets.token_urlsafe(32),
            created_at=created_at,
            updated_at=updated_at,
        )
        db.add(order)
        for index in range(stage_index + 1):
            db.add(ProgressUpdate(
                order_id=order.id,
                stage=STAGES[index],
                note="Demo update — replace with live workshop progress.",
                created_at=created_at + timedelta(days=index * 2),
            ))
        db.add(EmailNotification(
            order_id=order.id,
            recipient=order.client_email,
            subject=f"Demo notification for {order.id}",
            body="Seeded demo record. No email was sent.",
            status="dry_run",
        ))

    db.commit()

