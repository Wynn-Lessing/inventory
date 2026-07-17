from __future__ import annotations

import hashlib
import json
import shutil
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable

from openpyxl import load_workbook
from sqlalchemy import select

from app.database import SessionLocal
from app.models import (
    AnnualGMVTarget,
    ImportErrorRow,
    InTransitSnapshot,
    InventorySnapshot,
    MonthlyGMV,
    OutboundRecord,
    RawImportRow,
    SKU,
    UploadBatch,
)

DATASET_HEADERS: dict[str, list[str]] = {
    "product": ["SKU编码", "SKU名称", "SPU名称", "产品品类", "供应商名称", "成本单价", "库存策略", "生命周期", "采购提前期", "最小起订量", "现货率目标"],
    "monthly_gmv": ["SKU编码", "月份", "月度GMV", "GMV排名", "产品层级"],
    "inventory_snapshot": ["SKU编码", "在仓库存", "仓库", "日期"],
    "in_transit": ["SKU编码", "在途库存", "未交订单", "日期"],
    "outbound": ["SKU编码", "出库日期", "仓库", "出库数量"],
    "annual_gmv_target": ["年份", "月份", "GMV目标"],
    "definition": ["字段名称", "分类", "数据来源", "计算公式", "规则", "动态性"],
}


class ValidationIssue(ValueError):
    def __init__(self, message: str, column: str | None = None, duplicate: bool = False):
        super().__init__(message)
        self.column = column
        self.duplicate = duplicate


def normalize(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def row_hash(data: dict[str, Any]) -> str:
    payload = json.dumps({key: normalize(value) for key, value in sorted(data.items())}, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def required_text(data: dict[str, Any], name: str) -> str:
    value = data.get(name)
    if value is None or str(value).strip() == "":
        raise ValidationIssue("必填字段为空", name)
    return str(value).strip()


def decimal_value(data: dict[str, Any], name: str, *, minimum: Decimal | None = Decimal("0")) -> Decimal:
    raw = data.get(name)
    if raw is None or str(raw).strip() == "":
        raise ValidationIssue("必填字段为空", name)
    try:
        value = Decimal(str(raw))
    except InvalidOperation as exc:
        raise ValidationIssue("必须为数值", name) from exc
    if minimum is not None and value < minimum:
        raise ValidationIssue(f"不得小于{minimum}", name)
    return value


def integer_value(data: dict[str, Any], name: str, *, minimum: int = 0) -> int:
    value = decimal_value(data, name, minimum=Decimal(minimum))
    if value != value.to_integral_value():
        raise ValidationIssue("必须为整数", name)
    return int(value)


def date_value(data: dict[str, Any], name: str, *, month_only: bool = False) -> date:
    raw = data.get(name)
    if isinstance(raw, datetime):
        result = raw.date()
    elif isinstance(raw, date):
        result = raw
    elif raw is None or str(raw).strip() == "":
        raise ValidationIssue("必填字段为空", name)
    else:
        text = str(raw).strip().replace("/", "-")
        try:
            result = datetime.strptime(text, "%Y-%m" if len(text) == 7 else "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValidationIssue("日期格式应为YYYY-MM-DD或YYYY-MM", name) from exc
    return result.replace(day=1) if month_only else result


def boolean_value(raw: Any, default: bool = True) -> bool:
    if raw is None or str(raw).strip() == "":
        return default
    if isinstance(raw, bool):
        return raw
    text = str(raw).strip().lower()
    if text in {"是", "true", "1", "y", "yes"}:
        return True
    if text in {"否", "false", "0", "n", "no"}:
        return False
    raise ValidationIssue("布尔字段应为是/否", "是否确认")


def ensure_sku(db, sku_code: str) -> None:
    if db.scalar(select(SKU.id).where(SKU.sku_code == sku_code)) is None:
        raise ValidationIssue("SKU编码在产品基础信息中不存在", "SKU编码")


def build_product(db, data: dict[str, Any], batch_id: str, _: str) -> SKU:
    code = required_text(data, "SKU编码")
    if db.scalar(select(SKU.id).where(SKU.sku_code == code)):
        raise ValidationIssue("SKU编码已存在；如需变更请使用数据维护", "SKU编码", duplicate=True)
    package = data.get("采购包装单位")
    return SKU(
        sku_code=code,
        sku_name=required_text(data, "SKU名称"),
        spu_name=required_text(data, "SPU名称"),
        category=required_text(data, "产品品类"),
        supplier_name=required_text(data, "供应商名称"),
        unit_cost=decimal_value(data, "成本单价"),
        inventory_strategy=required_text(data, "库存策略"),
        lifecycle=required_text(data, "生命周期"),
        lead_time_days=integer_value(data, "采购提前期"),
        moq=integer_value(data, "最小起订量", minimum=1),
        package_size=integer_value(data, "采购包装单位", minimum=1) if package not in (None, "") else None,
        stock_rate_target=decimal_value(data, "现货率目标", minimum=Decimal("0")),
        source_batch_id=batch_id,
    )


def build_monthly_gmv(db, data: dict[str, Any], batch_id: str, _: str) -> MonthlyGMV:
    sku = required_text(data, "SKU编码")
    ensure_sku(db, sku)
    month = date_value(data, "月份", month_only=True)
    if db.scalar(select(MonthlyGMV.id).where(MonthlyGMV.sku_code == sku, MonthlyGMV.month == month)):
        raise ValidationIssue("相同SKU和月份已存在", "月份", duplicate=True)
    return MonthlyGMV(sku_code=sku, month=month, gmv=decimal_value(data, "月度GMV"), gmv_rank=integer_value(data, "GMV排名", minimum=1), product_level=required_text(data, "产品层级"), source_batch_id=batch_id)


def build_inventory(db, data: dict[str, Any], batch_id: str, _: str) -> InventorySnapshot:
    sku = required_text(data, "SKU编码")
    ensure_sku(db, sku)
    warehouse = required_text(data, "仓库")
    snapshot_date = date_value(data, "日期")
    if db.scalar(select(InventorySnapshot.id).where(InventorySnapshot.sku_code == sku, InventorySnapshot.warehouse == warehouse, InventorySnapshot.snapshot_date == snapshot_date)):
        raise ValidationIssue("相同SKU、仓库、日期的库存快照已存在", "日期", duplicate=True)
    return InventorySnapshot(sku_code=sku, warehouse=warehouse, snapshot_date=snapshot_date, on_hand_qty=decimal_value(data, "在仓库存"), source_batch_id=batch_id)


def build_transit(db, data: dict[str, Any], batch_id: str, _: str) -> InTransitSnapshot:
    sku = required_text(data, "SKU编码")
    ensure_sku(db, sku)
    warehouse = str(data.get("目的仓库") or "").strip() or None
    snapshot_date = date_value(data, "日期")
    if db.scalar(select(InTransitSnapshot.id).where(InTransitSnapshot.sku_code == sku, InTransitSnapshot.destination_warehouse == warehouse, InTransitSnapshot.snapshot_date == snapshot_date)):
        raise ValidationIssue("相同SKU、目的仓库、日期的在途快照已存在", "日期", duplicate=True)
    arrival = data.get("预计到货日期")
    return InTransitSnapshot(
        sku_code=sku, destination_warehouse=warehouse, snapshot_date=snapshot_date,
        in_transit_qty=decimal_value(data, "在途库存"), open_order_qty=decimal_value(data, "未交订单"),
        is_confirmed=boolean_value(data.get("是否确认")),
        expected_arrival_date=date_value(data, "预计到货日期") if arrival not in (None, "") else None,
        source_batch_id=batch_id,
    )


def build_outbound(db, data: dict[str, Any], batch_id: str, digest: str) -> OutboundRecord:
    sku = required_text(data, "SKU编码")
    ensure_sku(db, sku)
    source_no = str(data.get("出库流水号") or "").strip() or None
    unique_hash = hashlib.sha256(f"{source_no or digest}".encode()).hexdigest()
    if db.scalar(select(OutboundRecord.id).where(OutboundRecord.source_hash == unique_hash)):
        raise ValidationIssue("相同出库流水已存在", "出库流水号", duplicate=True)
    return OutboundRecord(
        source_record_no=source_no, source_hash=unique_hash, sku_code=sku,
        outbound_date=date_value(data, "出库日期"), warehouse=required_text(data, "仓库"),
        outbound_qty=decimal_value(data, "出库数量"), source_batch_id=batch_id,
    )


def build_target(db, data: dict[str, Any], batch_id: str, _: str) -> AnnualGMVTarget:
    year = integer_value(data, "年份", minimum=2000)
    month = integer_value(data, "月份", minimum=1)
    if month > 12:
        raise ValidationIssue("月份必须在1到12之间", "月份")
    if db.scalar(select(AnnualGMVTarget.id).where(AnnualGMVTarget.year == year, AnnualGMVTarget.month == month)):
        raise ValidationIssue("相同年份和月份的目标已存在", "月份", duplicate=True)
    return AnnualGMVTarget(year=year, month=month, gmv_target=decimal_value(data, "GMV目标"), source_batch_id=batch_id)


BUILDERS: dict[str, Callable] = {
    "product": build_product,
    "monthly_gmv": build_monthly_gmv,
    "inventory_snapshot": build_inventory,
    "in_transit": build_transit,
    "outbound": build_outbound,
    "annual_gmv_target": build_target,
}


def persist_issue(db, batch: UploadBatch, row_number: int, data: dict[str, Any], issue: ValidationIssue) -> None:
    db.add(ImportErrorRow(batch_id=batch.id, row_number=row_number, column_name=issue.column, reason=str(issue), raw_data={key: normalize(value) for key, value in data.items()}))
    if issue.duplicate:
        batch.duplicate_rows += 1
    else:
        batch.failed_rows += 1


def process_inventory_snapshot_rows(db, batch: UploadBatch, ws, headers: list[str], chunk_size: int = 2000) -> None:
    valid_skus = set(db.scalars(select(SKU.sku_code)).all())
    existing_keys = {
        (sku_code, warehouse, snapshot_date)
        for sku_code, warehouse, snapshot_date in db.execute(
            select(
                InventorySnapshot.sku_code,
                InventorySnapshot.warehouse,
                InventorySnapshot.snapshot_date,
            )
        ).all()
    }
    seen_hashes: set[str] = set()
    pending_raw: list[RawImportRow] = []
    pending_records: list[InventorySnapshot] = []
    pending_errors: list[ImportErrorRow] = []

    def flush_pending() -> None:
        if pending_raw:
            db.add_all(pending_raw)
        if pending_records:
            db.add_all(pending_records)
        if pending_errors:
            db.add_all(pending_errors)
        db.flush()
        db.commit()
        pending_raw.clear()
        pending_records.clear()
        pending_errors.clear()

    for row_number, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if all(value in (None, "") for value in row):
            continue
        data = {headers[index]: row[index] for index in range(min(len(headers), len(row))) if headers[index]}
        normalized_data = {key: normalize(value) for key, value in data.items()}
        digest = row_hash(data)
        batch.total_rows += 1
        raw = RawImportRow(
            batch_id=batch.id,
            row_number=row_number,
            raw_data=normalized_data,
            row_hash=digest,
        )
        pending_raw.append(raw)
        issue: ValidationIssue | None = None

        if digest in seen_hashes:
            issue = ValidationIssue("文件内存在完全重复行", duplicate=True)
        else:
            seen_hashes.add(digest)
            try:
                sku = required_text(data, "SKU编码")
                if sku not in valid_skus:
                    raise ValidationIssue("SKU编码在产品基础信息中不存在", "SKU编码")
                warehouse = required_text(data, "仓库")
                snapshot_date = date_value(data, "日期")
                business_key = (sku, warehouse, snapshot_date)
                if business_key in existing_keys:
                    raise ValidationIssue("相同SKU、仓库、日期的库存快照已存在", "日期", duplicate=True)
                pending_records.append(
                    InventorySnapshot(
                        sku_code=sku,
                        warehouse=warehouse,
                        snapshot_date=snapshot_date,
                        on_hand_qty=decimal_value(data, "在仓库存"),
                        source_batch_id=batch.id,
                    )
                )
                existing_keys.add(business_key)
                raw.status = "success"
                batch.success_rows += 1
            except ValidationIssue as caught:
                issue = caught

        if issue is not None:
            raw.status = "duplicate" if issue.duplicate else "failed"
            raw.error_message = str(issue)
            pending_errors.append(
                ImportErrorRow(
                    batch_id=batch.id,
                    row_number=row_number,
                    column_name=issue.column,
                    reason=str(issue),
                    raw_data=normalized_data,
                )
            )
            if issue.duplicate:
                batch.duplicate_rows += 1
            else:
                batch.failed_rows += 1

        if len(pending_raw) >= chunk_size:
            flush_pending()

    flush_pending()


def process_upload_batch(batch_id: str, source_path: str) -> None:
    workbook = None
    with SessionLocal() as db:
        batch = db.get(UploadBatch, batch_id)
        if batch is None:
            return
        batch.status = "processing"
        db.commit()
        try:
            workbook = load_workbook(source_path, read_only=True, data_only=True)
            ws = workbook.active
            headers = [str(cell.value).strip() if cell.value is not None else "" for cell in ws[1]]
            missing = [name for name in DATASET_HEADERS[batch.dataset_type] if name not in headers]
            if missing:
                issue = ValidationIssue(f"缺少必需字段: {', '.join(missing)}")
                persist_issue(db, batch, 1, {"headers": headers}, issue)
                batch.status = "failed"
                batch.completed_at = datetime.now(timezone.utc)
                db.commit()
                return

            if batch.dataset_type == "inventory_snapshot":
                process_inventory_snapshot_rows(db, batch, ws, headers)
                batch.status = "completed" if batch.failed_rows == 0 else "completed_with_errors"
                batch.completed_at = datetime.now(timezone.utc)
                db.commit()
                return

            seen_hashes: set[str] = set()
            for row_number, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
                if all(value in (None, "") for value in row):
                    continue
                data = {headers[index]: row[index] for index in range(min(len(headers), len(row))) if headers[index]}
                digest = row_hash(data)
                batch.total_rows += 1
                raw = RawImportRow(batch_id=batch.id, row_number=row_number, raw_data={key: normalize(value) for key, value in data.items()}, row_hash=digest)
                db.add(raw)
                if digest in seen_hashes:
                    issue = ValidationIssue("文件内存在完全重复行", duplicate=True)
                    raw.status = "duplicate"
                    raw.error_message = str(issue)
                    persist_issue(db, batch, row_number, data, issue)
                    continue
                seen_hashes.add(digest)
                try:
                    if batch.dataset_type == "definition":
                        raw.status = "success"
                    else:
                        record = BUILDERS[batch.dataset_type](db, data, batch.id, digest)
                        db.add(record)
                        db.flush()
                        raw.status = "success"
                    batch.success_rows += 1
                except ValidationIssue as issue:
                    raw.status = "duplicate" if issue.duplicate else "failed"
                    raw.error_message = str(issue)
                    persist_issue(db, batch, row_number, data, issue)
                db.flush()
            batch.status = "completed" if batch.failed_rows == 0 else "completed_with_errors"
            batch.completed_at = datetime.now(timezone.utc)
            db.commit()
        except Exception as exc:
            db.rollback()
            batch = db.get(UploadBatch, batch_id)
            if batch is not None:
                batch.status = "failed"
                batch.completed_at = datetime.now(timezone.utc)
                db.add(ImportErrorRow(batch_id=batch.id, row_number=0, reason=f"文件处理失败: {exc}", raw_data={}))
                db.commit()
        finally:
            if workbook is not None:
                workbook.close()
            try:
                Path(source_path).unlink(missing_ok=True)
            except PermissionError:
                # Windows antivirus/indexing may briefly retain a read handle; the
                # batch is already durable and a later storage cleanup can remove it.
                pass


def save_upload(source, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as target:
        shutil.copyfileobj(source, target)
