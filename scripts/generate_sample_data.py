from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook


def save(path: Path, headers: list[str], rows: list[list[object]]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "测试数据"
    ws.append(headers)
    for row in rows:
        ws.append(row)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    wb.save(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="生成仅用于验收的Excel测试数据，不会被系统自动导入")
    parser.add_argument("--output", type=Path, default=Path("sample_data"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    today = date.today()
    save(args.output / "01-产品基础信息.xlsx", ["SKU编码", "SKU名称", "SPU名称", "产品品类", "供应商名称", "成本单价", "库存策略", "生命周期", "采购提前期", "最小起订量", "采购包装单位", "现货率目标"], [
        ["TEST-SKU-001", "验收测试吸顶灯", "验收SPU-A", "吸顶灯", "验收供应商", 100, "入仓", "常规在售", 30, 5, 5, 0.95],
        ["TEST-SKU-002", "验收测试筒灯", "验收SPU-B", "筒灯", "验收供应商", 20, "入仓", "常规在售", 80, 40, None, 0.95],
        ["TEST-SKU-003", "验收测试直发灯", "验收SPU-C", "吊灯", "验收供应商", 300, "直发", "常规在售", 20, 5, 5, 0.95],
    ])
    save(args.output / "02-库存快照.xlsx", ["SKU编码", "在仓库存", "仓库", "日期"], [
        ["TEST-SKU-001", 12, "华东仓", today], ["TEST-SKU-002", 100, "华东仓", today], ["TEST-SKU-003", 10, "代发仓A", today],
    ])
    outbound_rows = []
    for offset in range(1, 91):
        day = today - timedelta(days=offset)
        outbound_rows.append([f"OUT-{offset:04d}-1", "TEST-SKU-001", day, "华东仓", 2 if offset <= 15 else 1])
        if offset % 5 == 0:
            outbound_rows.append([f"OUT-{offset:04d}-2", "TEST-SKU-002", day, "华东仓", 1])
    save(args.output / "03-每日出库流水.xlsx", ["出库流水号", "SKU编码", "出库日期", "仓库", "出库数量"], outbound_rows)
    save(args.output / "04-在途库存.xlsx", ["SKU编码", "在途库存", "未交订单", "日期", "目的仓库", "是否确认", "预计到货日期"], [
        ["TEST-SKU-001", 5, 10, today, "华东仓", "是", today + timedelta(days=15)],
        ["TEST-SKU-002", 0, 40, today, "华东仓", "是", today + timedelta(days=90)],
    ])
    save(args.output / "05-年度GMV目标.xlsx", ["年份", "月份", "GMV目标"], [[today.year, month, 100000 + month * 5000] for month in range(1, 13)])


if __name__ == "__main__":
    main()

