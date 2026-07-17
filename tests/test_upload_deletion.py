from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.database import Base
from app.main import remove_batch_business_data
from app.models import InventorySnapshot, SKU, UploadBatch


def test_remove_batch_business_data_deactivates_skus_and_deletes_facts() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        batch = UploadBatch(batch_no="UP-DELETE-TEST", dataset_type="product", filename="test.xlsx")
        db.add(batch)
        db.flush()
        sku = SKU(
            sku_code="SKU-DELETE-TEST",
            sku_name="删除测试",
            spu_name="SPU-DELETE-TEST",
            category="测试品类",
            supplier_name="测试供应商",
            unit_cost=Decimal("10"),
            inventory_strategy="备货",
            lifecycle="正常",
            lead_time_days=7,
            moq=1,
            source_batch_id=batch.id,
        )
        db.add(sku)
        db.flush()
        db.add(InventorySnapshot(
            sku_code=sku.sku_code,
            warehouse="测试仓",
            snapshot_date=date(2026, 7, 1),
            on_hand_qty=Decimal("12"),
            source_batch_id=batch.id,
        ))
        db.flush()

        remove_batch_business_data(db, batch)
        db.flush()

        assert sku.is_active is False
        assert db.scalar(select(func.count()).select_from(InventorySnapshot)) == 0
