from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict[str, Any]


class Page(BaseModel):
    items: list[dict[str, Any]]
    total: int
    page: int
    page_size: int


class MetricValue(BaseModel):
    value: Decimal | None = None
    display_value: str = "—"
    status_code: str = "data_insufficient"
    rule_version: str = "V1.0"


class DashboardResponse(BaseModel):
    updated_at: datetime | None = None
    period_start: date
    period_end: date
    metrics: dict[str, MetricValue]
    outbound_trend: list[dict[str, Any]] = Field(default_factory=list)
    saleable_distribution: list[dict[str, Any]] = Field(default_factory=list)
    turnover_distribution: list[dict[str, Any]] = Field(default_factory=list)
    alerts: list[dict[str, Any]] = Field(default_factory=list)


class InventoryUpdate(BaseModel):
    on_hand_qty: Decimal = Field(ge=0)
    reason: str = Field(min_length=2, max_length=500)


class ParameterUpdate(BaseModel):
    value: str
    reason: str = Field(min_length=2, max_length=500)


class ExportRequest(BaseModel):
    export_type: str
    filters: dict[str, Any] = Field(default_factory=dict)


class ReorderRequest(BaseModel):
    forecast_end_date: date | None = None
    sku_codes: list[str] | None = None

