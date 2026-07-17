from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.database import Base
from app.models import InventorySnapshot, OutboundRecord, SKU, StatusRule
from app.services import sku_metrics_many


def test_sku_metrics_many_calculates_inventory_kpis_with_constant_query_count() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        skus = [
            SKU(
                sku_code=f"SKU-{index}",
                sku_name=f"商品{index}",
                spu_name="SPU",
                category="品类",
                supplier_name="供应商",
                unit_cost=Decimal("5"),
                inventory_strategy="备货",
                lifecycle="常规在售",
                lead_time_days=7,
                moq=1,
            )
            for index in range(1, 4)
        ]
        db.add_all(skus)
        db.add_all([
            StatusRule(
                version="V1.0",
                group_code="saleable",
                status_code="healthy",
                label="健康",
                lower_bound=Decimal("0"),
                upper_bound=None,
                lower_inclusive=True,
                upper_inclusive=False,
                color="#8FA98B",
                sort_order=1,
            ),
            StatusRule(
                version="V1.0",
                group_code="turnover",
                status_code="normal",
                label="正常",
                lower_bound=Decimal("0"),
                upper_bound=None,
                lower_inclusive=True,
                upper_inclusive=False,
                color="#8FA98B",
                sort_order=1,
            ),
        ])
        for sku in skus:
            db.add_all([
                InventorySnapshot(
                    sku_code=sku.sku_code,
                    warehouse="主仓",
                    snapshot_date=date(2026, 6, 17),
                    on_hand_qty=Decimal("10"),
                    source_batch_id="batch-opening",
                ),
                InventorySnapshot(
                    sku_code=sku.sku_code,
                    warehouse="主仓",
                    snapshot_date=date(2026, 6, 30),
                    on_hand_qty=Decimal("20"),
                    source_batch_id="batch-closing",
                ),
                OutboundRecord(
                    source_hash=f"outbound-{sku.sku_code}",
                    sku_code=sku.sku_code,
                    outbound_date=date(2026, 6, 20),
                    warehouse="主仓",
                    outbound_qty=Decimal("30"),
                    source_batch_id="batch-outbound",
                ),
            ])
        db.commit()

        query_count = 0

        def count_queries(*_args) -> None:
            nonlocal query_count
            query_count += 1

        event.listen(engine, "before_cursor_execute", count_queries)
        rows = sku_metrics_many(db, skus, date(2026, 6, 17), date(2026, 7, 16))
        event.remove(engine, "before_cursor_execute", count_queries)

        assert len(rows) == 3
        assert rows[0]["on_hand_qty"] == Decimal("20")
        assert rows[0]["inventory_value"] == Decimal("100")
        assert rows[0]["turnover_days"] == Decimal("15")
        assert query_count <= 7
