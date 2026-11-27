import logging
import secrets
from calendar import monthrange
from datetime import date, datetime, timezone
from typing import Annotated
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, inspect, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .assistant_service import respond as assistant_respond
from .auth import (
    SESSION_MAX_AGE_SECONDS,
    AuthenticatedUser,
    create_session_token,
    credentials_match,
    hash_employee_password,
    read_session_token,
    verify_employee_password,
)
from .db import Base, SessionLocal, engine, get_db
from .email_service import confirmation_email, progress_email, send_order_email
from .models import Employee, Order, ProgressUpdate
from .schemas import AssistantRequest, EmployeeCreate, LoginRequest, OrderCreate, OrderUpdate
from .seed import seed_demo_data
from .settings import (
    APP_BASE_URL,
    API_BASE_URL,
    EMPLOYEE_PASSWORD,
    EMPLOYEE_USERNAME,
    OWNER_PASSWORD,
    OWNER_USERNAME,
    PROJECT_DIR,
    SESSION_SECRET,
)
from .workflow import CATEGORIES, STAGES

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("shiva_shakthi")

FRONTEND_DIR = PROJECT_DIR / "frontend"
UPLOAD_DIR = PROJECT_DIR / "backend" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Shiva Shakthi Engineering Works | Work Progress")
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys([APP_BASE_URL, "http://localhost:5173", "http://127.0.0.1:5173"])),
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.on_event("startup")
def initialize_database() -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_warranty_columns()
    with SessionLocal() as db:
        seed_demo_data(db)


def _ensure_warranty_columns() -> None:
    columns = {column["name"] for column in inspect(engine).get_columns("orders")}
    with engine.begin() as connection:
        if "warranty_start_date" not in columns:
            connection.execute(text("ALTER TABLE orders ADD COLUMN warranty_start_date DATE"))
        if "warranty_duration_months" not in columns:
            connection.execute(text("ALTER TABLE orders ADD COLUMN warranty_duration_months INTEGER"))
    with SessionLocal() as db:
        legacy_orders = db.scalars(
            select(Order).where(
                Order.warranty_start_date.is_(None) | Order.warranty_duration_months.is_(None)
            )
        ).all()
        for order in legacy_orders:
            if order.warranty_start_date is None:
                created_at = order.created_at
                order.warranty_start_date = created_at.date() if isinstance(created_at, datetime) else date.today()
            if order.warranty_duration_months is None:
                order.warranty_duration_months = 12
        if legacy_orders:
            db.commit()


def _warranty_expiry(start_date: date, duration_months: int) -> date:
    month_index = start_date.month - 1 + duration_months
    year = start_date.year + month_index // 12
    month = month_index % 12 + 1
    return date(year, month, min(start_date.day, monthrange(year, month)[1]))


def _auth_configuration_ready() -> bool:
    optional_employee_account_valid = not (EMPLOYEE_USERNAME or EMPLOYEE_PASSWORD) or bool(
        EMPLOYEE_USERNAME
        and len(EMPLOYEE_PASSWORD) >= 12
        and EMPLOYEE_USERNAME.casefold() != OWNER_USERNAME.casefold()
        and "\0" not in EMPLOYEE_USERNAME
    )
    return bool(
        OWNER_USERNAME
        and len(OWNER_PASSWORD) >= 12
        and "\0" not in OWNER_USERNAME
        and optional_employee_account_valid
        and len(SESSION_SECRET) >= 32
    )


def current_user(request: Request, db: Session = Depends(get_db)) -> AuthenticatedUser:
    if not _auth_configuration_ready():
        raise HTTPException(status_code=503, detail="Workshop authentication is not configured")
    user = read_session_token(request.cookies.get("shiva_session"), SESSION_SECRET)
    if user is None:
        raise HTTPException(status_code=401, detail="Sign in to access the workshop")
    if user.role == "owner" and (user.username != OWNER_USERNAME or user.employee_id is not None):
        raise HTTPException(status_code=401, detail="This session is no longer valid")
    if user.role == "employee":
        if user.employee_id is None:
            if not EMPLOYEE_USERNAME or user.username != EMPLOYEE_USERNAME:
                raise HTTPException(status_code=401, detail="This session is no longer valid")
        else:
            employee = db.get(Employee, user.employee_id)
            if (
                employee is None
                or not employee.is_active
                or employee.username != user.username
                or employee.session_version != user.session_version
            ):
                raise HTTPException(status_code=401, detail="This employee account is inactive")
    return user


def owner_only(user: AuthenticatedUser = Depends(current_user)) -> AuthenticatedUser:
    if user.role != "owner":
        raise HTTPException(status_code=403, detail="Owner access is required")
    return user


@app.post("/api/auth/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    if not _auth_configuration_ready():
        raise HTTPException(
            status_code=503,
            detail=(
                "Authentication is not configured. Set both role accounts and a SESSION_SECRET "
                "of at least 32 characters."
            ),
        )
    user = credentials_match(
        payload.username,
        payload.password,
        OWNER_USERNAME,
        OWNER_PASSWORD,
        EMPLOYEE_USERNAME,
        EMPLOYEE_PASSWORD,
    )
    if user is None:
        employee = db.scalar(
            select(Employee).where(
                func.lower(Employee.username) == payload.username.strip().lower(),
                Employee.is_active.is_(True),
            )
        )
        if employee is not None and verify_employee_password(payload.password, employee.password_hash):
            user = AuthenticatedUser(
                username=employee.username,
                role="employee",
                employee_id=employee.id,
                session_version=employee.session_version,
            )
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    response.set_cookie(
        "shiva_session",
        create_session_token(
            user.username,
            user.role,
            SESSION_SECRET,
            employee_id=user.employee_id,
            session_version=user.session_version,
        ),
        max_age=SESSION_MAX_AGE_SECONDS,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
        path="/",
    )
    return {"username": user.username, "role": user.role}


@app.get("/api/auth/me")
def who_am_i(user: AuthenticatedUser = Depends(current_user)):
    return {"username": user.username, "role": user.role}


@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie("shiva_session", path="/", httponly=True, samesite="lax")
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def frontend_root():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/track/{token}", include_in_schema=False)
def frontend_track(token: str):
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "shiva-shakthi-management"}


@app.get("/api/meta")
def metadata():
    return {"stages": STAGES, "categories": CATEGORIES}


def serialize_employee(employee: Employee) -> dict:
    return {
        "id": employee.id,
        "employee_name": employee.employee_name,
        "username": employee.username,
        "role": employee.role,
        "is_active": employee.is_active,
        "created_at": employee.created_at.isoformat(),
    }


@app.post("/api/employees", status_code=201)
def create_employee(
    payload: EmployeeCreate,
    db: Session = Depends(get_db),
    _user: AuthenticatedUser = Depends(owner_only),
):
    reserved_usernames = {OWNER_USERNAME.casefold(), EMPLOYEE_USERNAME.casefold()} - {""}
    if payload.username.casefold() in reserved_usernames:
        raise HTTPException(status_code=409, detail="Username is reserved for a configured account")
    existing = db.scalar(
        select(Employee.id).where(func.lower(Employee.username) == payload.username)
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="That username is already in use")
    employee = Employee(
        employee_name=payload.employee_name,
        username=payload.username,
        password_hash=hash_employee_password(payload.password),
    )
    db.add(employee)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="That username is already in use") from exc
    db.refresh(employee)
    return serialize_employee(employee)


@app.get("/api/employees")
def list_employees(
    db: Session = Depends(get_db),
    _user: AuthenticatedUser = Depends(owner_only),
):
    employees = db.scalars(select(Employee).order_by(Employee.created_at.desc(), Employee.id.desc())).all()
    return [serialize_employee(employee) for employee in employees]


@app.patch("/api/employees/{employee_id}/toggle")
def toggle_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    _user: AuthenticatedUser = Depends(owner_only),
):
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    employee.is_active = not employee.is_active
    employee.session_version += 1
    db.commit()
    db.refresh(employee)
    return serialize_employee(employee)


def serialize_order(order: Order, role: str = "owner") -> dict:
    result = {
        "id": order.id,
        "client_name": order.client_name,
        "client_email": order.client_email,
        "client_phone": order.client_phone,
        "site_address": order.site_address,
        "category": order.category,
        "material_specs": order.material_specs,
        "dimensions": order.dimensions,
        "quoted_amount": str(order.quoted_amount),
        "estimated_completion_date": order.estimated_completion_date.isoformat(),
        "warranty_start_date": order.warranty_start_date.isoformat(),
        "warranty_duration_months": order.warranty_duration_months,
        "warranty_expiry_date": _warranty_expiry(
            order.warranty_start_date, order.warranty_duration_months
        ).isoformat(),
        "stage": order.stage,
        "tracking_token": order.tracking_token,
        "tracking_url": f"{APP_BASE_URL}/track/{order.tracking_token}",
        "created_at": order.created_at.isoformat(),
        "updated_at": order.updated_at.isoformat(),
        "progress": [
            {
                "id": update.id,
                "stage": update.stage,
                "note": update.note,
                "photo_url": f"{API_BASE_URL}/uploads/{update.photo_filename}" if update.photo_filename else None,
                "created_at": update.created_at.isoformat(),
            }
            for update in order.progress
        ],
    }
    if role == "owner":
        result["email_notifications"] = [
            {
                "id": notification.id,
                "recipient": notification.recipient,
                "subject": notification.subject,
                "status": notification.status,
                "error": notification.error,
                "created_at": notification.created_at.isoformat(),
                "sent_at": notification.sent_at.isoformat() if notification.sent_at else None,
            }
            for notification in order.email_notifications
        ]
    else:
        for field in (
            "client_email",
            "quoted_amount",
            "warranty_start_date",
            "warranty_duration_months",
            "warranty_expiry_date",
        ):
            result.pop(field)
    return result


@app.get("/api/orders")
def list_orders(
    q: str = "",
    stage: str = "",
    category: str = "",
    user: AuthenticatedUser = Depends(current_user),
    db: Session = Depends(get_db),
):
    options = [selectinload(Order.progress)]
    if user.role == "owner":
        options.append(selectinload(Order.email_notifications))
    statement = select(Order).options(*options).order_by(Order.created_at.desc())
    if user.role == "employee":
        statement = statement.where(Order.stage != STAGES[-1])
    if q.strip():
        term = f"%{q.strip()}%"
        statement = statement.where(or_(
            Order.id.ilike(term),
            Order.client_name.ilike(term),
            Order.category.ilike(term),
            Order.site_address.ilike(term),
        ))
    if stage:
        statement = statement.where(Order.stage == stage)
    if category:
        statement = statement.where(Order.category == category)
    return [serialize_order(order, user.role) for order in db.scalars(statement).all()]


@app.post("/api/orders", status_code=201)
def create_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    _user: AuthenticatedUser = Depends(owner_only),
):
    order = Order(
        id=f"SSW-{date.today().year}-{secrets.token_hex(3).upper()}",
        **payload.model_dump(),
        stage=STAGES[0],
        tracking_token=secrets.token_urlsafe(32),
    )
    db.add(order)
    db.flush()
    db.add(ProgressUpdate(order_id=order.id, stage=order.stage, note="Order confirmed. Measurement scheduling is underway."))
    db.commit()
    order = db.scalar(
        select(Order).options(selectinload(Order.progress), selectinload(Order.email_notifications))
        .where(Order.id == order.id)
    )
    subject, body = confirmation_email(order)
    email = send_order_email(db, order, subject, body)
    db.expire(order, ["email_notifications"])
    return {"order": serialize_order(order), "email_status": email.status, "email_error": email.error}


@app.put("/api/orders/{order_id}")
def update_order(
    order_id: str,
    payload: OrderUpdate,
    db: Session = Depends(get_db),
    _user: AuthenticatedUser = Depends(owner_only),
):
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    for field, value in payload.model_dump().items():
        setattr(order, field, value)
    order.updated_at = datetime.now(timezone.utc)
    db.commit()
    refreshed = db.scalar(
        select(Order).options(selectinload(Order.progress), selectinload(Order.email_notifications))
        .where(Order.id == order.id)
    )
    return serialize_order(refreshed)


@app.get("/api/orders/{order_id}")
def get_order(
    order_id: str,
    user: AuthenticatedUser = Depends(current_user),
    db: Session = Depends(get_db),
):
    options = [selectinload(Order.progress)]
    if user.role == "owner":
        options.append(selectinload(Order.email_notifications))
    order = db.scalar(select(Order).options(*options).where(Order.id == order_id))
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if user.role == "employee" and order.stage == STAGES[-1]:
        raise HTTPException(status_code=404, detail="Order not found")
    return serialize_order(order, user.role)


@app.post("/api/orders/{order_id}/progress")
async def update_progress(
    order_id: str,
    stage: Annotated[str, Form()],
    note: Annotated[str, Form()] = "",
    photo: Annotated[UploadFile | None, File()] = None,
    user: AuthenticatedUser = Depends(current_user),
    db: Session = Depends(get_db),
):
    order = db.scalar(
        select(Order).options(selectinload(Order.progress), selectinload(Order.email_notifications))
        .where(Order.id == order_id)
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if user.role == "employee" and order.stage == STAGES[-1]:
        raise HTTPException(status_code=403, detail="Employees can only update active orders")
    if stage not in STAGES:
        raise HTTPException(status_code=422, detail="Choose a valid work stage")
    current_index = STAGES.index(order.stage)
    target_index = STAGES.index(stage)
    if target_index not in (current_index, current_index + 1):
        raise HTTPException(status_code=409, detail="Stages must be advanced one step at a time")
    if not note.strip() and stage == order.stage:
        raise HTTPException(status_code=422, detail="Add a progress note or advance to the next stage")
    if len(note) > 2000:
        raise HTTPException(status_code=422, detail="Progress note must be 2,000 characters or fewer")

    photo_filename = None
    if photo and photo.filename:
        if photo.content_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise HTTPException(status_code=415, detail="Progress photos must be JPG, PNG, or WebP")
        content = await photo.read(5 * 1024 * 1024 + 1)
        if len(content) > 5 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Progress photos must be 5 MB or smaller")
        extension = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}[photo.content_type]
        photo_filename = f"{uuid4().hex}{extension}"
        (UPLOAD_DIR / photo_filename).write_bytes(content)

    order.stage = stage
    order.updated_at = datetime.now(timezone.utc)
    db.add(ProgressUpdate(order_id=order.id, stage=stage, note=note.strip(), photo_filename=photo_filename))
    db.commit()
    db.refresh(order)

    subject, body = progress_email(order, note.strip())
    email = send_order_email(db, order, subject, body)
    db.expire(order, ["progress", "email_notifications"])
    refreshed = db.scalar(
        select(Order).options(selectinload(Order.progress), selectinload(Order.email_notifications))
        .where(Order.id == order.id)
    )
    return {
        "order": serialize_order(refreshed, user.role),
        "email_status": email.status,
        "email_error": email.error,
    }


@app.get("/api/track/{token}")
def track_order(token: str, db: Session = Depends(get_db)):
    order = db.scalar(
        select(Order).options(selectinload(Order.progress))
        .where(Order.tracking_token == token)
    )
    if order is None:
        raise HTTPException(status_code=404, detail="This tracking link is invalid or has expired")
    return {
        "id": order.id,
        "category": order.category,
        "material_specs": order.material_specs,
        "dimensions": order.dimensions,
        "stage": order.stage,
        "estimated_completion_date": order.estimated_completion_date.isoformat(),
        "progress": [
            {
                "stage": update.stage,
                "note": update.note,
                "photo_url": f"{API_BASE_URL}/uploads/{update.photo_filename}" if update.photo_filename else None,
                "created_at": update.created_at.isoformat(),
            }
            for update in order.progress
        ],
    }


@app.post("/api/assistant")
async def assistant(
    payload: AssistantRequest,
    user: AuthenticatedUser = Depends(current_user),
    db: Session = Depends(get_db),
):
    if user.role == "employee" and payload.mode != "measurements":
        raise HTTPException(status_code=403, detail="Employees can only use measurement parsing")
    try:
        answer, provider = await assistant_respond(db, payload.message, payload.mode)
    except httpx.HTTPError as exc:
        logger.exception("AI provider request failed")
        raise HTTPException(status_code=502, detail=f"AI provider request failed: {exc}") from exc
    except (KeyError, ValueError, TypeError, IndexError) as exc:
        logger.exception("AI provider returned an invalid response")
        raise HTTPException(status_code=502, detail="AI provider returned an invalid response") from exc
    return {"answer": answer, "provider": provider}

