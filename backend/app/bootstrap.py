from __future__ import annotations

from decimal import Decimal

from openpyxl import load_workbook
from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.models import MetricDefinition, RuleParameter, StatusRule, User
from app.security import hash_password


def seed_admin(db) -> None:
    settings = get_settings()
    user = db.scalar(select(User).where(User.username == settings.admin_username))
    if user is None:
        db.add(User(
            username=settings.admin_username,
            display_name=settings.admin_display_name,
            password_hash=hash_password(settings.admin_password),
            role="admin",
        ))


def seed_rules_from_definition(db) -> None:
    definition_path = get_settings().template_dir / "定义表.xlsx"
    if not definition_path.exists():
        raise RuntimeError(f"定义表不存在: {definition_path}")
    wb = load_workbook(definition_path, read_only=True, data_only=True)

    if db.scalar(select(MetricDefinition.id).limit(1)) is None:
        ws = wb["指标定义"]
        for version, code, name, expression, zero_policy, source in ws.iter_rows(min_row=2, values_only=True):
            db.add(MetricDefinition(version=str(version), code=str(code), name=str(name), expression=str(expression), zero_policy=zero_policy, source_reference=source))

    ws = wb["参数配置"]
    for version, key, value, value_type, unit, scope, description in ws.iter_rows(min_row=2, values_only=True):
        exists = db.scalar(select(RuleParameter.id).where(RuleParameter.version == str(version), RuleParameter.key == str(key), RuleParameter.scope == str(scope)))
        if exists is None:
            db.add(RuleParameter(version=str(version), key=str(key), value=str(value), value_type=str(value_type), unit=unit, scope=str(scope), description=description))

    if db.scalar(select(StatusRule.id).limit(1)) is None:
        ws = wb["状态规则"]
        for row in ws.iter_rows(min_row=2, values_only=True):
            version, group, code, label, lower, upper, lower_inc, upper_inc, color, order = row
            db.add(StatusRule(
                version=str(version), group_code=str(group), status_code=str(code), label=str(label),
                lower_bound=Decimal(str(lower)) if lower is not None else None,
                upper_bound=Decimal(str(upper)) if upper is not None else None,
                lower_inclusive=bool(lower_inc), upper_inclusive=bool(upper_inc),
                color=str(color), sort_order=int(order),
            ))


def main() -> None:
    settings = get_settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as db:
        seed_admin(db)
        seed_rules_from_definition(db)
        db.commit()


if __name__ == "__main__":
    main()
