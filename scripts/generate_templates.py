from __future__ import annotations

import argparse
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
RULE_CONFIG = ROOT / "config" / "rules-v1.json"

TEMPLATES = {
    "产品基础信息模板.xlsx": ["SKU编码", "SKU名称", "SPU名称", "产品品类", "供应商名称", "成本单价", "库存策略", "生命周期", "采购提前期", "最小起订量", "采购包装单位", "现货率目标"],
    "月度GMV模板.xlsx": ["SKU编码", "月份", "月度GMV", "GMV排名", "产品层级"],
    "库存快照模板.xlsx": ["SKU编码", "在仓库存", "仓库", "日期"],
    "在途库存模板.xlsx": ["SKU编码", "在途库存", "未交订单", "日期", "目的仓库", "是否确认", "预计到货日期"],
    "每日出库流水模板.xlsx": ["出库流水号", "SKU编码", "出库日期", "仓库", "出库数量"],
    "年度GMV目标模板.xlsx": ["年份", "月份", "GMV目标"],
}


def style_sheet(ws) -> None:
    fill = PatternFill("solid", fgColor="E8EADF")
    for cell in ws[1]:
        cell.fill = fill
        cell.font = Font(bold=True, color="2F332D")
        cell.alignment = Alignment(horizontal="center")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for index, column in enumerate(ws.columns, 1):
        max_len = max((len(str(cell.value or "")) for cell in column), default=12)
        ws.column_dimensions[get_column_letter(index)].width = min(max(max_len + 4, 14), 36)


def create_upload_template(path: Path, headers: list[str]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "上传数据"
    ws.append(headers)
    style_sheet(ws)
    wb.save(path)


def create_definition_table(path: Path, config: dict) -> None:
    wb = Workbook()
    metrics = wb.active
    metrics.title = "指标定义"
    metrics.append(["版本", "指标编码", "指标名称", "结构化公式", "零值处理", "来源"])
    for item in config["metrics"]:
        metrics.append([config["version"], item["code"], item["name"], item["expression"], item.get("zero_policy"), item.get("source_reference")])
    style_sheet(metrics)

    params = wb.create_sheet("参数配置")
    params.append(["版本", "参数键", "参数值", "类型", "单位", "适用范围", "说明"])
    for item in config["parameters"]:
        params.append([config["version"], item["key"], item["value"], item["value_type"], item.get("unit"), item["scope"], item.get("description")])
    style_sheet(params)

    statuses = wb.create_sheet("状态规则")
    statuses.append(["版本", "规则组", "状态编码", "状态名称", "下限", "上限", "包含下限", "包含上限", "颜色", "排序"])
    for item in config["statuses"]:
        statuses.append([config["version"], item["group_code"], item["status_code"], item["label"], item.get("lower_bound"), item.get("upper_bound"), item["lower_inclusive"], item["upper_inclusive"], item["color"], item["sort_order"]])
    style_sheet(statuses)
    wb.save(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "templates")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    config = json.loads(RULE_CONFIG.read_text(encoding="utf-8"))
    for filename, headers in TEMPLATES.items():
        create_upload_template(args.output / filename, headers)
    create_definition_table(args.output / "定义表.xlsx", config)


if __name__ == "__main__":
    main()

