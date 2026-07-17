from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.security import OAuth2PasswordRequestForm
from openpyxl import Workbook
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.calculations import penetration_rate
from app.database import get_db
from app.exports import build_export
from app.ingestion import DATASET_HEADERS, process_upload_batch, save_upload
from app.models import (
    AnnualGMVTarget,
    AuditLog,
    ExportJob,
    ImportErrorRow,
    InTransitSnapshot,
    InventorySnapshot,
    MetricDefinition,
    MonthlyGMV,
    OutboundRecord,
    RawImportRow,
    RuleParameter,
    SKU,
    StatusRule,
    UploadBatch,
    User,
)
from app.schemas import ExportRequest, InventoryUpdate, ParameterUpdate, ReorderRequest
from app.security import create_access_token, get_current_user, require_admin, verify_password
from app.services import (
    daily_outbound_map,
    inventory_by_sku,
    reorder_plan,
    replenishment_plan,
    sku_metrics_many,
    stock_rate_proxy,
    warehouse_turnover_metric,
)

settings = get_settings()
app = FastAPI(title=settings.app_name, version="1.0.0", openapi_url=f"{settings.api_prefix}/openapi.json")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def as_json(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def model_dict(instance, fields: list[str]) -> dict:
    return {field: as_json(getattr(instance, field)) for field in fields}


def remove_batch_business_data(db: Session, batch: UploadBatch) -> None:
    """Remove standard-layer rows while retaining the batch tombstone for audit/FK history."""
    for model in [MonthlyGMV, InventorySnapshot, InTransitSnapshot, OutboundRecord, AnnualGMVTarget]:
        db.execute(delete(model).where(model.source_batch_id == batch.id))
    for sku in db.scalars(select(SKU).where(SKU.source_batch_id == batch.id)).all():
        sku.is_active = False


def metric(value, display: str | None = None, state: str = "normal") -> dict:
    return {"value": as_json(value), "display_value": display if display is not None else ("—" if value is None else str(value)), "status_code": state, "rule_version": "V1.0"}


@app.get(f"{settings.api_prefix}/health")
def health() -> dict:
    return {"status": "ok", "service": settings.app_name, "version": "1.0.0"}


@app.post(f"{settings.api_prefix}/auth/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)) -> dict:
    user = db.scalar(select(User).where(User.username == form.username, User.is_active.is_(True)))
    if user is None or not verify_password(form.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
    return {
        "access_token": create_access_token(user),
        "token_type": "bearer",
        "user": {"id": user.id, "username": user.username, "display_name": user.display_name, "role": user.role},
    }


@app.get(f"{settings.api_prefix}/auth/me")
def me(user: User = Depends(get_current_user)) -> dict:
    return {"id": user.id, "username": user.username, "display_name": user.display_name, "role": user.role}


@app.get(f"{settings.api_prefix}/metadata/filters")
def metadata_filters(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> dict:
    def distinct(column, *conditions):
        return [value for value in db.scalars(select(column).where(column.is_not(None), *conditions).distinct().order_by(column)).all() if value]
    inventory_statuses = [
        {"value": row.status_code, "label": row.label}
        for row in db.scalars(
            select(StatusRule)
            .where(StatusRule.group_code == "saleable")
            .order_by(StatusRule.sort_order)
        ).all()
    ]
    inventory_statuses.extend([
        {"value": "no_recent_outbound", "label": "无近期出库"},
        {"value": "no_inventory_no_outbound", "label": "无库存无出库"},
    ])
    return {
        "sku_codes": distinct(SKU.sku_code, SKU.is_active.is_(True)),
        "sku_names": distinct(SKU.sku_name, SKU.is_active.is_(True)),
        "categories": distinct(SKU.category, SKU.is_active.is_(True)),
        "spus": distinct(SKU.spu_name, SKU.is_active.is_(True)),
        "suppliers": distinct(SKU.supplier_name, SKU.is_active.is_(True)),
        "lifecycles": distinct(SKU.lifecycle, SKU.is_active.is_(True)),
        "inventory_strategies": distinct(SKU.inventory_strategy, SKU.is_active.is_(True)),
        "product_levels": distinct(MonthlyGMV.product_level),
        "warehouses": distinct(InventorySnapshot.warehouse),
        "inventory_statuses": inventory_statuses,
    }


@app.get(f"{settings.api_prefix}/dashboard/overview")
def dashboard_overview(
    start_date: date | None = None,
    end_date: date | None = None,
    sku_code: str | None = None,
    sku_name: str | None = None,
    category: str | None = None,
    spu: str | None = None,
    supplier: str | None = None,
    lifecycle: str | None = None,
    inventory_strategy: str | None = None,
    saleable_status: str | None = None,
    warehouse: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict:
    end = end_date or date.today()
    start = start_date or (end - timedelta(days=29))
    if start > end:
        raise HTTPException(422, "开始日期不能晚于结束日期")
    conditions = [SKU.is_active.is_(True)]
    if sku_code:
        conditions.append(SKU.sku_code == sku_code)
    if sku_name:
        conditions.append(SKU.sku_name == sku_name)
    if category:
        conditions.append(SKU.category == category)
    if spu:
        conditions.append(SKU.spu_name == spu)
    if supplier:
        conditions.append(SKU.supplier_name == supplier)
    if lifecycle:
        conditions.append(SKU.lifecycle == lifecycle)
    if inventory_strategy:
        conditions.append(SKU.inventory_strategy == inventory_strategy)
    skus = db.scalars(select(SKU).where(*conditions).order_by(SKU.sku_code)).all()
    included_skus = [sku for sku in skus if sku.inventory_strategy != "直发"]
    has_inventory = db.scalar(select(func.count()).select_from(InventorySnapshot)) > 0
    has_outbound = db.scalar(select(func.count()).select_from(OutboundRecord)) > 0

    rows = sku_metrics_many(db, included_skus, start, end, warehouse)
    if saleable_status:
        rows = [row for row in rows if row["saleable_status"] == saleable_status]
        matched_codes = {row["sku_code"] for row in rows}
        included_skus = [sku for sku in included_skus if sku.sku_code in matched_codes]
    turnover, inventory_value = warehouse_turnover_metric(db, start, end, warehouse, [sku.sku_code for sku in included_skus])
    stagnant_value = sum((row["inventory_value"] for row in rows if row["turnover_status"] == "stagnant"), Decimal("0"))
    stock_rate = stock_rate_proxy(db, start, end, included_skus, warehouse) if has_outbound else None
    penetration_conditions = [
        OutboundRecord.outbound_date >= start,
        OutboundRecord.outbound_date <= end,
        OutboundRecord.sku_code.in_([sku.sku_code for sku in included_skus]),
    ]
    if warehouse:
        penetration_conditions.append(OutboundRecord.warehouse == warehouse)
    all_warehouse_outbound_qty = db.scalar(
        select(func.coalesce(func.sum(OutboundRecord.outbound_qty), 0)).where(*penetration_conditions)
    ) or Decimal("0")
    consignment_outbound_qty = db.scalar(
        select(func.coalesce(func.sum(OutboundRecord.outbound_qty), 0)).where(
            *penetration_conditions,
            OutboundRecord.warehouse == "代发仓",
        )
    ) or Decimal("0")
    penetration = penetration_rate(consignment_outbound_qty, all_warehouse_outbound_qty)
    alerts = []
    for row in rows:
        alert_type = None
        if row["saleable_status"] == "stockout":
            alert_type = "缺货"
        elif row["saleable_status"] == "warning":
            alert_type = "可售预警"
        elif row["turnover_status"] == "warning":
            alert_type = "周转预警"
        elif row["turnover_status"] == "stagnant":
            alert_type = "呆滞"
        elif row["turnover_status"] == "no_movement" and row["inventory_value"] > 0:
            alert_type = "无动销库存"
        if alert_type:
            alerts.append({"sku_code": row["sku_code"], "sku_name": row["sku_name"], "category": row["category"], "alert_type": alert_type, "current_status": row["saleable_status_label"] if "可售" in alert_type or alert_type == "缺货" else row["turnover_status_label"], "reason": "由当前计算周期和V1.0规则识别"})

    trend_map = daily_outbound_map(db, start, end, warehouse, [sku.sku_code for sku in included_skus])
    costs = {sku.sku_code: sku.unit_cost for sku in included_skus}
    trend = []
    cursor = start
    while cursor <= end:
        qty = sum((day_map.get(cursor, Decimal("0")) for day_map in trend_map.values()), Decimal("0"))
        value = sum((day_map.get(cursor, Decimal("0")) * costs.get(code, Decimal("0")) for code, day_map in trend_map.items()), Decimal("0"))
        trend.append({"date": cursor.isoformat(), "outbound_qty": float(qty), "outbound_value": float(value)})
        cursor += timedelta(days=1)

    def distribution(field: str, label_field: str, order: list[tuple[str, str]]) -> list[dict]:
        grouped: dict[tuple[str, str], int] = {}
        for row in rows:
            key = (row[field], row[label_field])
            grouped[key] = grouped.get(key, 0) + 1
        ordered = [
            {"status": status, "label": label, "count": grouped.pop((status, label), 0)}
            for status, label in order
        ]
        ordered.extend(
            {"status": key[0], "label": key[1], "count": count}
            for key, count in grouped.items()
        )
        return ordered

    denominator = inventory_value if inventory_value else Decimal("0")
    benchmark_keys = {
        "warehouse_turnover_days": "kpi_turnover_target_days",
        "penetration_rate": "kpi_penetration_target_rate",
        "stock_rate": "kpi_stock_rate_target",
        "stagnant_ratio": "kpi_stagnant_ratio_target",
    }
    benchmark_rows = db.scalars(select(RuleParameter).where(RuleParameter.scope == "global", RuleParameter.key.in_(benchmark_keys.values()), RuleParameter.enabled.is_(True))).all()
    configured_benchmarks = {row.key: Decimal(row.value) for row in benchmark_rows}
    return {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "metrics": {
            "warehouse_turnover_days": metric(turnover.value, turnover.display_value, turnover.status_code) if has_outbound and has_inventory else metric(None, "—", "data_insufficient"),
            "penetration_rate": metric(penetration.value, penetration.display_value, penetration.status_code),
            "stock_rate": metric(stock_rate, f"{stock_rate * 100:.1f}%" if stock_rate is not None else "数据不足", "normal" if stock_rate is not None else "data_insufficient"),
            "inventory_value": metric(inventory_value if has_inventory else None, f"{inventory_value / Decimal('10000'):,.2f} 万元" if has_inventory else "—", "normal" if has_inventory else "data_insufficient"),
            "stagnant_inventory_value": metric(stagnant_value if has_inventory else None, f"{stagnant_value / Decimal('10000'):,.2f} 万元" if has_inventory else "—", "normal" if has_inventory else "data_insufficient"),
            "stagnant_ratio": metric(stagnant_value / denominator if denominator else None, f"{stagnant_value / denominator * 100:.1f}%" if denominator else "—", "normal" if denominator else "data_insufficient"),
        },
        "benchmarks": {
            metric_code: float(configured_benchmarks[parameter_key] * (Decimal("100") if "rate" in parameter_key or "ratio" in parameter_key else Decimal("1")))
            for metric_code, parameter_key in benchmark_keys.items()
            if parameter_key in configured_benchmarks
        },
        "outbound_trend": trend if has_outbound else [],
        "saleable_distribution": distribution("saleable_status", "saleable_status_label", [
            ("stockout", "缺货"), ("warning", "预警"), ("healthy", "健康"), ("saturated", "饱和"),
            ("redundant", "冗余"), ("severe_redundant", "严重冗余"),
            ("no_recent_outbound", "无近期出库"), ("no_inventory_no_outbound", "无库存无出库"),
        ]),
        "turnover_distribution": distribution("turnover_status", "turnover_status_label", [
            ("normal", "正常"), ("warning", "预警"), ("stagnant", "呆滞"), ("no_movement", "无动销库存"),
        ]),
        "alerts": alerts[:200],
    }


@app.get(f"{settings.api_prefix}/data/summary")
def data_summary(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    start_date: date | None = None,
    end_date: date | None = None,
    keyword: str | None = None,
    sku_code: str | None = None,
    sku_name: str | None = None,
    category: str | None = None,
    spu: str | None = None,
    supplier: str | None = None,
    lifecycle: str | None = None,
    inventory_strategy: str | None = None,
    saleable_status: str | None = None,
    warehouse: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict:
    end = end_date or date.today()
    start = start_date or end - timedelta(days=29)
    conditions = [SKU.is_active.is_(True)]
    if sku_code:
        conditions.append(SKU.sku_code == sku_code)
    if sku_name:
        conditions.append(SKU.sku_name == sku_name)
    if keyword:
        pattern = f"%{keyword}%"
        conditions.append(SKU.sku_code.ilike(pattern) | SKU.sku_name.ilike(pattern) | SKU.spu_name.ilike(pattern))
    if category:
        conditions.append(SKU.category == category)
    if spu:
        conditions.append(SKU.spu_name == spu)
    if supplier:
        conditions.append(SKU.supplier_name == supplier)
    if lifecycle:
        conditions.append(SKU.lifecycle == lifecycle)
    if inventory_strategy:
        conditions.append(SKU.inventory_strategy == inventory_strategy)
    query = select(SKU).where(*conditions).order_by(SKU.sku_code)
    if saleable_status:
        matching_skus = db.scalars(query).all()
        all_items = [
            item
            for item in sku_metrics_many(db, matching_skus, start, end, warehouse)
            if item["saleable_status"] == saleable_status
        ]
        total = len(all_items)
        items = all_items[(page - 1) * page_size:page * page_size]
    else:
        total = db.scalar(select(func.count()).select_from(SKU).where(*conditions)) or 0
        skus = db.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()
        items = sku_metrics_many(db, skus, start, end, warehouse)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@app.get(f"{settings.api_prefix}/analytics/outbound")
def outbound_analysis(
    start_date: date | None = None,
    end_date: date | None = None,
    warehouse: str | None = None,
    sku_code: str | None = None,
    sku_name: str | None = None,
    category: str | None = None,
    spu: str | None = None,
    supplier: str | None = None,
    lifecycle: str | None = None,
    inventory_strategy: str | None = None,
    saleable_status: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict:
    end = end_date or date.today()
    start = start_date or end - timedelta(days=29)
    conditions = [OutboundRecord.outbound_date >= start, OutboundRecord.outbound_date <= end]
    if warehouse:
        conditions.append(OutboundRecord.warehouse == warehouse)
    if sku_code:
        conditions.append(SKU.sku_code == sku_code)
    if sku_name:
        conditions.append(SKU.sku_name == sku_name)
    if category:
        conditions.append(SKU.category == category)
    if spu:
        conditions.append(SKU.spu_name == spu)
    if supplier:
        conditions.append(SKU.supplier_name == supplier)
    if lifecycle:
        conditions.append(SKU.lifecycle == lifecycle)
    if inventory_strategy:
        conditions.append(SKU.inventory_strategy == inventory_strategy)
    if saleable_status:
        sku_conditions = [SKU.is_active.is_(True)]
        if sku_code:
            sku_conditions.append(SKU.sku_code == sku_code)
        if sku_name:
            sku_conditions.append(SKU.sku_name == sku_name)
        if category:
            sku_conditions.append(SKU.category == category)
        if spu:
            sku_conditions.append(SKU.spu_name == spu)
        if supplier:
            sku_conditions.append(SKU.supplier_name == supplier)
        if lifecycle:
            sku_conditions.append(SKU.lifecycle == lifecycle)
        if inventory_strategy:
            sku_conditions.append(SKU.inventory_strategy == inventory_strategy)
        matching_skus = db.scalars(select(SKU).where(*sku_conditions)).all()
        matching_codes = [
            item["sku_code"]
            for item in sku_metrics_many(db, matching_skus, start, end, warehouse)
            if item["saleable_status"] == saleable_status
        ]
        conditions.append(SKU.sku_code.in_(matching_codes))
    rows = db.execute(
        select(OutboundRecord.outbound_date, func.sum(OutboundRecord.outbound_qty), func.sum(OutboundRecord.outbound_qty * SKU.unit_cost))
        .join(SKU, SKU.sku_code == OutboundRecord.sku_code)
        .where(*conditions)
        .group_by(OutboundRecord.outbound_date)
        .order_by(OutboundRecord.outbound_date)
    ).all()
    warehouse_rows = db.execute(
        select(OutboundRecord.warehouse, func.sum(OutboundRecord.outbound_qty), func.sum(OutboundRecord.outbound_qty * SKU.unit_cost))
        .join(SKU, SKU.sku_code == OutboundRecord.sku_code)
        .where(*conditions)
        .group_by(OutboundRecord.warehouse)
        .order_by(OutboundRecord.warehouse)
    ).all()
    spu_value = func.sum(OutboundRecord.outbound_qty * SKU.unit_cost).label("outbound_value")
    spu_rows = db.execute(
        select(SKU.spu_name, spu_value)
        .join(SKU, SKU.sku_code == OutboundRecord.sku_code)
        .where(*conditions)
        .group_by(SKU.spu_name)
        .order_by(spu_value.desc())
        .limit(70)
    ).all()
    total_warehouse_value = sum((value or Decimal("0") for _, _, value in warehouse_rows), Decimal("0"))
    return {
        "trend": [{"date": day.isoformat(), "quantity": float(qty), "value": float(value)} for day, qty, value in rows],
        "warehouse_comparison": [
            {
                "warehouse": name,
                "quantity": float(qty),
                "value": float(value),
                "value_share": float((value or Decimal("0")) / total_warehouse_value) if total_warehouse_value else 0.0,
            }
            for name, qty, value in warehouse_rows
        ],
        "spu_ranking": [{"spu_name": name, "value": float(value)} for name, value in spu_rows],
    }


@app.get(f"{settings.api_prefix}/analytics/replenishment")
def get_replenishment(
    cutoff: date | None = None,
    warehouse: str | None = None,
    sku_code: str | None = None,
    sku_name: str | None = None,
    category: str | None = None,
    spu: str | None = None,
    supplier: str | None = None,
    lifecycle: str | None = None,
    inventory_strategy: str | None = None,
    saleable_status: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict:
    items = replenishment_plan(
        db,
        cutoff or date.today(),
        warehouse,
        sku_code=sku_code,
        sku_name=sku_name,
        category=category,
        spu=spu,
        supplier=supplier,
        lifecycle=lifecycle,
        inventory_strategy=inventory_strategy,
    )
    if saleable_status:
        items = [item for item in items if item["saleable_status"] == saleable_status]
    return {"items": items, "total": len(items), "rule_version": "V1.0"}


@app.post(f"{settings.api_prefix}/analytics/reorder")
def get_reorder(
    payload: ReorderRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict:
    items = reorder_plan(db, date.today(), payload.forecast_end_date, payload.sku_codes)
    return {"items": items, "total": len(items), "rule_version": "V1.0"}


@app.post(f"{settings.api_prefix}/uploads", status_code=202)
def upload_file(
    background_tasks: BackgroundTasks,
    dataset_type: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    if dataset_type not in DATASET_HEADERS:
        raise HTTPException(422, "不支持的数据类型")
    if not file.filename or Path(file.filename).suffix.lower() not in {".xlsx", ".xlsm"}:
        raise HTTPException(422, "仅支持.xlsx或.xlsm文件")
    now = datetime.now(timezone.utc)
    batch = UploadBatch(
        batch_no=f"UP{now:%Y%m%d%H%M%S}-{uuid4().hex[:6].upper()}",
        dataset_type=dataset_type,
        filename=Path(file.filename).name,
        uploaded_by=user.id,
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    path = settings.storage_dir / "uploads" / f"{batch.id}{Path(file.filename).suffix.lower()}"
    save_upload(file.file, path)
    background_tasks.add_task(process_upload_batch, batch.id, str(path))
    return {"id": batch.id, "batch_no": batch.batch_no, "status": batch.status}


@app.get(f"{settings.api_prefix}/uploads")
def list_uploads(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db), _: User = Depends(get_current_user),
) -> dict:
    visible = UploadBatch.status != "deleted"
    total = db.scalar(select(func.count()).select_from(UploadBatch).where(visible)) or 0
    rows = db.scalars(select(UploadBatch).where(visible).order_by(UploadBatch.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    fields = ["id", "batch_no", "dataset_type", "filename", "status", "total_rows", "success_rows", "failed_rows", "duplicate_rows", "created_at", "completed_at", "rolled_back_at"]
    return {"items": [model_dict(row, fields) for row in rows], "total": total, "page": page, "page_size": page_size}


@app.get(f"{settings.api_prefix}/uploads/{{batch_id}}")
def upload_detail(batch_id: str, db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> dict:
    batch = db.get(UploadBatch, batch_id)
    if batch is None or batch.status == "deleted":
        raise HTTPException(404, "批次不存在")
    errors = db.scalars(select(ImportErrorRow).where(ImportErrorRow.batch_id == batch_id).order_by(ImportErrorRow.row_number).limit(100)).all()
    fields = ["id", "batch_no", "dataset_type", "filename", "status", "total_rows", "success_rows", "failed_rows", "duplicate_rows", "created_at", "completed_at", "rolled_back_at"]
    return {**model_dict(batch, fields), "errors": [model_dict(row, ["row_number", "column_name", "reason", "raw_data"]) for row in errors]}


@app.get(f"{settings.api_prefix}/uploads/{{batch_id}}/errors.xlsx")
def download_errors(batch_id: str, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    batch = db.get(UploadBatch, batch_id)
    if batch is None:
        raise HTTPException(404, "批次不存在")
    errors = db.scalars(select(ImportErrorRow).where(ImportErrorRow.batch_id == batch_id).order_by(ImportErrorRow.row_number)).all()
    wb = Workbook()
    ws = wb.active
    ws.title = "错误明细"
    ws.append(["行号", "列名", "异常原因", "原始数据"])
    for row in errors:
        ws.append([row.row_number, row.column_name, row.reason, str(row.raw_data)])
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return StreamingResponse(output, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{batch.batch_no}-errors.xlsx"'})


@app.post(f"{settings.api_prefix}/uploads/{{batch_id}}/rollback")
def rollback_upload(batch_id: str, reason: str = Form(...), db: Session = Depends(get_db), user: User = Depends(require_admin)) -> dict:
    batch = db.get(UploadBatch, batch_id)
    if batch is None:
        raise HTTPException(404, "批次不存在")
    if batch.rolled_back_at is not None:
        raise HTTPException(409, "该批次已回滚")
    remove_batch_business_data(db, batch)
    batch.rolled_back_at = datetime.now(timezone.utc)
    batch.status = "rolled_back"
    db.add(AuditLog(table_name="upload_batches", record_key=batch.batch_no, field_name="status", old_value="completed", new_value="rolled_back", operator_id=user.id, operator_name=user.display_name, reason=reason, operation_type="rollback", upload_batch_no=batch.batch_no))
    db.commit()
    return {"status": "rolled_back", "batch_no": batch.batch_no}


@app.delete(f"{settings.api_prefix}/uploads/{{batch_id}}")
def delete_upload_batch(
    batch_id: str,
    reason: str = Query(..., min_length=2, max_length=500),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> dict:
    batch = db.get(UploadBatch, batch_id)
    if batch is None or batch.status == "deleted":
        raise HTTPException(404, "批次不存在")
    if batch.status in {"pending", "processing"}:
        raise HTTPException(409, "批次仍在处理中，暂不可删除")
    old_status = batch.status
    remove_batch_business_data(db, batch)
    db.execute(delete(ImportErrorRow).where(ImportErrorRow.batch_id == batch.id))
    db.execute(delete(RawImportRow).where(RawImportRow.batch_id == batch.id))
    batch.status = "deleted"
    db.add(AuditLog(
        table_name="upload_batches",
        record_key=batch.batch_no,
        field_name="record",
        old_value=old_status,
        new_value="deleted",
        operator_id=user.id,
        operator_name=user.display_name,
        reason=reason,
        operation_type="delete",
        upload_batch_no=batch.batch_no,
    ))
    db.commit()
    return {"status": "deleted", "batch_no": batch.batch_no}


@app.get(f"{settings.api_prefix}/templates/{{dataset_type}}")
def download_template(dataset_type: str, _: User = Depends(get_current_user)):
    names = {
        "product": "产品基础信息模板.xlsx", "monthly_gmv": "月度GMV模板.xlsx", "inventory_snapshot": "库存快照模板.xlsx",
        "in_transit": "在途库存模板.xlsx", "outbound": "每日出库流水模板.xlsx", "annual_gmv_target": "年度GMV目标模板.xlsx", "definition": "定义表.xlsx",
    }
    filename = names.get(dataset_type)
    path = settings.template_dir / filename if filename else None
    if path is None or not path.exists():
        raise HTTPException(404, "模板不存在")
    return FileResponse(path, filename=filename)


@app.patch(f"{settings.api_prefix}/maintenance/inventory/{{record_id}}")
def update_inventory(record_id: str, payload: InventoryUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    record = db.get(InventorySnapshot, record_id)
    if record is None:
        raise HTTPException(404, "库存记录不存在")
    old = record.on_hand_qty
    record.on_hand_qty = payload.on_hand_qty
    batch = db.get(UploadBatch, record.source_batch_id)
    db.add(AuditLog(table_name="inventory_snapshots", record_key=record.id, field_name="on_hand_qty", old_value=str(old), new_value=str(payload.on_hand_qty), operator_id=user.id, operator_name=user.display_name, reason=payload.reason, operation_type="update", upload_batch_no=batch.batch_no if batch else None))
    db.commit()
    return {"id": record.id, "on_hand_qty": float(record.on_hand_qty)}


@app.get(f"{settings.api_prefix}/maintenance/inventory")
def list_inventory_records(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), keyword: str | None = None,
    db: Session = Depends(get_db), _: User = Depends(get_current_user),
) -> dict:
    conditions = []
    if keyword:
        pattern = f"%{keyword}%"
        conditions.append(InventorySnapshot.sku_code.ilike(pattern) | InventorySnapshot.warehouse.ilike(pattern))
    total = db.scalar(select(func.count()).select_from(InventorySnapshot).where(*conditions)) or 0
    rows = db.scalars(select(InventorySnapshot).where(*conditions).order_by(InventorySnapshot.snapshot_date.desc(), InventorySnapshot.sku_code).offset((page - 1) * page_size).limit(page_size)).all()
    fields = ["id", "sku_code", "warehouse", "snapshot_date", "on_hand_qty", "source_batch_id"]
    return {"items": [model_dict(row, fields) for row in rows], "total": total, "page": page, "page_size": page_size}


@app.get(f"{settings.api_prefix}/audit-logs")
def list_audit_logs(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db), _: User = Depends(get_current_user),
) -> dict:
    total = db.scalar(select(func.count()).select_from(AuditLog)) or 0
    rows = db.scalars(select(AuditLog).order_by(AuditLog.operated_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    fields = ["id", "table_name", "record_key", "field_name", "old_value", "new_value", "operator_name", "reason", "operation_type", "upload_batch_no", "operated_at"]
    return {"items": [model_dict(row, fields) for row in rows], "total": total, "page": page, "page_size": page_size}


@app.get(f"{settings.api_prefix}/parameters")
def list_parameters(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> dict:
    params = db.scalars(select(RuleParameter).order_by(RuleParameter.scope, RuleParameter.key)).all()
    metrics = db.scalars(select(MetricDefinition).order_by(MetricDefinition.code)).all()
    statuses = db.scalars(select(StatusRule).order_by(StatusRule.group_code, StatusRule.sort_order)).all()
    return {
        "parameters": [model_dict(row, ["id", "version", "key", "value", "value_type", "unit", "scope", "description", "enabled", "updated_at"]) for row in params],
        "metrics": [model_dict(row, ["id", "version", "code", "name", "expression", "zero_policy", "source_reference", "enabled"]) for row in metrics],
        "statuses": [model_dict(row, ["id", "version", "group_code", "status_code", "label", "lower_bound", "upper_bound", "lower_inclusive", "upper_inclusive", "color", "sort_order"]) for row in statuses],
    }


@app.patch(f"{settings.api_prefix}/parameters/{{parameter_id}}")
def update_parameter(parameter_id: str, payload: ParameterUpdate, db: Session = Depends(get_db), user: User = Depends(require_admin)) -> dict:
    parameter = db.get(RuleParameter, parameter_id)
    if parameter is None:
        raise HTTPException(404, "参数不存在")
    old = parameter.value
    try:
        if parameter.value_type == "integer":
            int(payload.value)
        elif parameter.value_type == "decimal":
            Decimal(payload.value)
    except Exception as exc:
        raise HTTPException(422, "参数值类型不正确") from exc
    parameter.value = payload.value
    db.add(AuditLog(table_name="rule_parameters", record_key=parameter.id, field_name="value", old_value=old, new_value=payload.value, operator_id=user.id, operator_name=user.display_name, reason=payload.reason, operation_type="update", upload_batch_no=None))
    db.commit()
    return model_dict(parameter, ["id", "version", "key", "value", "scope", "updated_at"])


@app.post(f"{settings.api_prefix}/exports", status_code=202)
def create_export(payload: ExportRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    if payload.export_type not in {"replenishment", "reorder"}:
        raise HTTPException(422, "不支持的导出类型")
    job = ExportJob(export_type=payload.export_type, filters=payload.filters, requested_by=user.id)
    db.add(job)
    db.commit()
    db.refresh(job)
    background_tasks.add_task(build_export, job.id)
    return {"id": job.id, "status": job.status}


@app.get(f"{settings.api_prefix}/exports")
def list_exports(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> dict:
    rows = db.scalars(select(ExportJob).order_by(ExportJob.created_at.desc()).limit(100)).all()
    fields = ["id", "export_type", "status", "filters", "error_message", "created_at", "completed_at"]
    return {"items": [model_dict(row, fields) for row in rows]}


@app.get(f"{settings.api_prefix}/exports/{{job_id}}/download")
def download_export(job_id: str, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    job = db.get(ExportJob, job_id)
    if job is None:
        raise HTTPException(404, "导出任务不存在")
    if job.status != "completed" or not job.file_path or not Path(job.file_path).exists():
        raise HTTPException(409, "导出文件尚未生成")
    return FileResponse(job.file_path, filename=Path(job.file_path).name)
