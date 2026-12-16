"""Schemas de entrada da API."""

from datetime import date

from pydantic import BaseModel, Field, field_validator


class WorkOrderCreate(BaseModel):
    customer_name: str = Field(min_length=2, max_length=100)
    phone: str = Field(min_length=8, max_length=24)
    equipment_type: str = Field(min_length=2, max_length=60)
    brand: str = Field(min_length=1, max_length=60)
    model: str = Field(min_length=1, max_length=80)
    serial_number: str | None = Field(default=None, max_length=80)
    problem: str = Field(min_length=5, max_length=1000)
    promised_at: date | None = None

    @field_validator(
        "customer_name",
        "phone",
        "equipment_type",
        "brand",
        "model",
        "serial_number",
        "problem",
        mode="before",
    )
    @classmethod
    def trim_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class WorkOrderStatusUpdate(BaseModel):
    status: str = Field(min_length=3, max_length=30)
    estimate_cents: int | None = Field(default=None, gt=0, le=500_000_000)
