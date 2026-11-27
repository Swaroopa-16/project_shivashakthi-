from datetime import date
from decimal import Decimal
from pydantic import BaseModel, EmailStr, Field, field_validator

from .workflow import CATEGORIES


class OrderCreate(BaseModel):
    client_name: str = Field(min_length=2, max_length=120)
    client_email: EmailStr
    client_phone: str = Field(min_length=7, max_length=32)
    site_address: str = Field(min_length=8, max_length=500)
    category: str
    material_specs: str = Field(min_length=2, max_length=500)
    dimensions: str = Field(min_length=2, max_length=300)
    quoted_amount: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    estimated_completion_date: date
    warranty_start_date: date
    warranty_duration_months: int = Field(ge=1, le=120)

    @field_validator("category")
    @classmethod
    def category_must_be_supported(cls, value: str) -> str:
        if value not in CATEGORIES:
            raise ValueError("Choose a supported fabrication category")
        return value


class OrderUpdate(OrderCreate):
    pass


class AssistantRequest(BaseModel):
    mode: str = Field(default="ask", pattern="^(ask|draft|measurements)$")
    message: str = Field(min_length=2, max_length=4000)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)


class EmployeeCreate(BaseModel):
    employee_name: str = Field(min_length=2, max_length=120)
    username: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("employee_name")
    @classmethod
    def employee_name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Employee name must contain at least 2 characters")
        return value

    @field_validator("username")
    @classmethod
    def username_is_normalized(cls, value: str) -> str:
        value = value.strip().lower()
        if len(value) < 3:
            raise ValueError("Username must contain at least 3 characters")
        return value

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be 72 UTF-8 bytes or fewer")
        return value

