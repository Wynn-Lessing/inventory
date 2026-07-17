from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RuleParameter, StatusRule


@dataclass(frozen=True)
class RuleSet:
    version: str
    forecast_weight_15d: Decimal
    forecast_weight_30d: Decimal
    replenishment_target_days: Decimal
    category_minimums: dict[str, Decimal]


def get_rule_set(db: Session, version: str = "V1.0") -> RuleSet:
    rows = db.scalars(
        select(RuleParameter).where(
            RuleParameter.version == version,
            RuleParameter.enabled.is_(True),
        )
    ).all()
    values = {row.key: Decimal(row.value) for row in rows if row.value_type in {"decimal", "integer"}}
    category_minimums = {
        row.scope.removeprefix("category:"): Decimal(row.value)
        for row in rows
        if row.key == "category_minimum_replenishment" and row.scope.startswith("category:")
    }
    required = ["forecast_weight_15d", "forecast_weight_30d", "replenishment_target_days"]
    missing = [key for key in required if key not in values]
    if missing:
        raise RuntimeError(f"规则参数缺失: {', '.join(missing)}")
    return RuleSet(
        version=version,
        forecast_weight_15d=values["forecast_weight_15d"],
        forecast_weight_30d=values["forecast_weight_30d"],
        replenishment_target_days=values["replenishment_target_days"],
        category_minimums=category_minimums,
    )


def classify(db: Session, group_code: str, value: Decimal, version: str = "V1.0") -> tuple[str, str]:
    rules = db.scalars(
        select(StatusRule)
        .where(StatusRule.version == version, StatusRule.group_code == group_code)
        .order_by(StatusRule.sort_order)
    ).all()
    for rule in rules:
        lower_ok = rule.lower_bound is None or value > rule.lower_bound or (rule.lower_inclusive and value == rule.lower_bound)
        upper_ok = rule.upper_bound is None or value < rule.upper_bound or (rule.upper_inclusive and value == rule.upper_bound)
        if lower_ok and upper_ok:
            return rule.status_code, rule.label
    return "exception", "异常值"
