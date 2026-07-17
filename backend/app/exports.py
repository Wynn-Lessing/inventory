from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import Workbook

from app.config import get_settings
from app.database import SessionLocal
from app.models import ExportJob
from app.services import reorder_plan, replenishment_plan


def stringify(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def build_export(job_id: str) -> None:
    with SessionLocal() as db:
        job = db.get(ExportJob, job_id)
        if job is None:
            return
        job.status = "processing"
        db.commit()
        try:
            cutoff_text = job.filters.get("cutoff")
            cutoff = date.fromisoformat(cutoff_text) if cutoff_text else date.today()
            if job.export_type == "reorder":
                end_text = job.filters.get("forecast_end_date")
                rows = reorder_plan(db, cutoff, date.fromisoformat(end_text) if end_text else None)
            else:
                rows = replenishment_plan(db, cutoff, job.filters.get("warehouse"))
            wb = Workbook()
            ws = wb.active
            ws.title = "导出结果"
            if rows:
                headers = list(rows[0].keys())
                ws.append(headers)
                for row in rows:
                    ws.append([stringify(row.get(key)) for key in headers])
                ws.freeze_panes = "A2"
                ws.auto_filter.ref = ws.dimensions
            else:
                ws.append(["说明"])
                ws.append(["当前筛选条件下无可导出数据"])
            output_dir = get_settings().storage_dir / "exports"
            output_dir.mkdir(parents=True, exist_ok=True)
            path = output_dir / f"{job.export_type}-{job.id}.xlsx"
            wb.save(path)
            job.file_path = str(path)
            job.status = "completed"
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
        except Exception as exc:
            db.rollback()
            job = db.get(ExportJob, job_id)
            if job is not None:
                job.status = "failed"
                job.error_message = str(exc)
                job.completed_at = datetime.now(timezone.utc)
                db.commit()
