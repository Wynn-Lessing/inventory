import json
from pathlib import Path


def test_rule_config_has_confirmed_v1_parameters() -> None:
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "config" / "rules-v1.json").read_text(encoding="utf-8"))
    values = {(item["key"], item["scope"]): item["value"] for item in config["parameters"]}
    assert values[("forecast_weight_15d", "global")] == "0.60"
    assert values[("forecast_weight_30d", "global")] == "0.40"
    assert values[("replenishment_target_days", "global")] == "15"
    assert values[("kpi_turnover_target_days", "global")] == "25"
    assert values[("kpi_penetration_target_rate", "global")] == "0.93"
    assert values[("kpi_stock_rate_target", "global")] == "0.90"
    assert values[("kpi_stagnant_ratio_target", "global")] == "0.10"


def test_status_boundaries_do_not_overlap() -> None:
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "config" / "rules-v1.json").read_text(encoding="utf-8"))
    saleable = [item for item in config["statuses"] if item["group_code"] == "saleable"]
    assert [item["label"] for item in saleable] == ["缺货", "预警", "健康", "饱和", "冗余", "严重冗余"]
    assert saleable[1]["lower_inclusive"] is False
    assert saleable[2]["lower_inclusive"] is True
