from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def new_uuid() -> str:
    return str(uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "app_users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(128))
    password_hash: Mapped[str] = mapped_column(String(512))
    role: Mapped[str] = mapped_column(String(32), default="business")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UploadBatch(Base):
    __tablename__ = "upload_batches"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    batch_no: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    dataset_type: Mapped[str] = mapped_column(String(40), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    success_rows: Mapped[int] = mapped_column(Integer, default=0)
    failed_rows: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("app_users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    raw_rows: Mapped[list[RawImportRow]] = relationship(back_populates="batch", cascade="all, delete-orphan")


class RawImportRow(Base):
    __tablename__ = "raw_import_rows"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("upload_batches.id", ondelete="CASCADE"), index=True)
    row_number: Mapped[int] = mapped_column(Integer)
    raw_data: Mapped[dict] = mapped_column(JSON)
    row_hash: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(24), default="pending")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    batch: Mapped[UploadBatch] = relationship(back_populates="raw_rows")
    __table_args__ = (UniqueConstraint("batch_id", "row_number", name="uq_raw_batch_row"),)


class ImportErrorRow(Base):
    __tablename__ = "import_error_rows"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("upload_batches.id", ondelete="CASCADE"), index=True)
    row_number: Mapped[int] = mapped_column(Integer)
    column_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    raw_data: Mapped[dict] = mapped_column(JSON)


class SKU(Base):
    __tablename__ = "skus"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    sku_code: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    sku_name: Mapped[str] = mapped_column(String(255))
    spu_name: Mapped[str] = mapped_column(String(255), index=True)
    category: Mapped[str] = mapped_column(String(128), index=True)
    supplier_name: Mapped[str] = mapped_column(String(255), index=True)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    inventory_strategy: Mapped[str] = mapped_column(String(40), index=True)
    lifecycle: Mapped[str] = mapped_column(String(40), index=True)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=0)
    moq: Mapped[int] = mapped_column(Integer, default=1)
    package_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stock_rate_target: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    source_batch_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("upload_batches.id"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class MonthlyGMV(Base):
    __tablename__ = "monthly_gmv"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    sku_code: Mapped[str] = mapped_column(String(80), ForeignKey("skus.sku_code"), index=True)
    month: Mapped[date] = mapped_column(Date, index=True)
    gmv: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    gmv_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    product_level: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    source_batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("upload_batches.id"), index=True)
    __table_args__ = (UniqueConstraint("sku_code", "month", name="uq_monthly_gmv_sku_month"),)


class InventorySnapshot(Base):
    __tablename__ = "inventory_snapshots"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    sku_code: Mapped[str] = mapped_column(String(80), ForeignKey("skus.sku_code"), index=True)
    warehouse: Mapped[str] = mapped_column(String(128), index=True)
    snapshot_date: Mapped[date] = mapped_column(Date, index=True)
    on_hand_qty: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    source_batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("upload_batches.id"), index=True)
    __table_args__ = (
        UniqueConstraint("sku_code", "warehouse", "snapshot_date", name="uq_inventory_snapshot_business"),
        Index("ix_inventory_sku_date", "sku_code", "snapshot_date"),
    )


class InTransitSnapshot(Base):
    __tablename__ = "in_transit_snapshots"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    sku_code: Mapped[str] = mapped_column(String(80), ForeignKey("skus.sku_code"), index=True)
    destination_warehouse: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    snapshot_date: Mapped[date] = mapped_column(Date, index=True)
    in_transit_qty: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    open_order_qty: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=0)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=True)
    expected_arrival_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("upload_batches.id"), index=True)
    __table_args__ = (UniqueConstraint("sku_code", "destination_warehouse", "snapshot_date", name="uq_transit_snapshot_business"),)


class OutboundRecord(Base):
    __tablename__ = "outbound_records"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_record_no: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    source_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    sku_code: Mapped[str] = mapped_column(String(80), ForeignKey("skus.sku_code"), index=True)
    outbound_date: Mapped[date] = mapped_column(Date, index=True)
    warehouse: Mapped[str] = mapped_column(String(128), index=True)
    outbound_qty: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    source_batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("upload_batches.id"), index=True)
    __table_args__ = (Index("ix_outbound_sku_date", "sku_code", "outbound_date"),)


class AnnualGMVTarget(Base):
    __tablename__ = "annual_gmv_targets"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    year: Mapped[int] = mapped_column(Integer, index=True)
    month: Mapped[int] = mapped_column(Integer)
    gmv_target: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    source_batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("upload_batches.id"), index=True)
    __table_args__ = (UniqueConstraint("year", "month", name="uq_gmv_target_year_month"),)


class RuleParameter(Base):
    __tablename__ = "rule_parameters"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    version: Mapped[str] = mapped_column(String(32), default="V1.0", index=True)
    key: Mapped[str] = mapped_column(String(128), index=True)
    value: Mapped[str] = mapped_column(String(255))
    value_type: Mapped[str] = mapped_column(String(20), default="decimal")
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    scope: Mapped[str] = mapped_column(String(64), default="global")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    __table_args__ = (UniqueConstraint("version", "key", "scope", name="uq_rule_parameter"),)


class MetricDefinition(Base):
    __tablename__ = "metric_definitions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    version: Mapped[str] = mapped_column(String(32), default="V1.0", index=True)
    code: Mapped[str] = mapped_column(String(128), index=True)
    name: Mapped[str] = mapped_column(String(128))
    expression: Mapped[str] = mapped_column(Text)
    zero_policy: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (UniqueConstraint("version", "code", name="uq_metric_definition"),)


class StatusRule(Base):
    __tablename__ = "status_rules"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    version: Mapped[str] = mapped_column(String(32), default="V1.0", index=True)
    group_code: Mapped[str] = mapped_column(String(64), index=True)
    status_code: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(64))
    lower_bound: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    upper_bound: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    lower_inclusive: Mapped[bool] = mapped_column(Boolean, default=True)
    upper_inclusive: Mapped[bool] = mapped_column(Boolean, default=False)
    color: Mapped[str] = mapped_column(String(16))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (UniqueConstraint("version", "group_code", "status_code", name="uq_status_rule"),)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    table_name: Mapped[str] = mapped_column(String(128), index=True)
    record_key: Mapped[str] = mapped_column(String(255), index=True)
    field_name: Mapped[str] = mapped_column(String(128))
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    operator_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("app_users.id"), nullable=True, index=True)
    operator_name: Mapped[str] = mapped_column(String(128))
    reason: Mapped[str] = mapped_column(Text)
    operation_type: Mapped[str] = mapped_column(String(32), index=True)
    upload_batch_no: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    operated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class ExportJob(Base):
    __tablename__ = "export_jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    export_type: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    filters: Mapped[dict] = mapped_column(JSON, default=dict)
    file_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("app_users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
