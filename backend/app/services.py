from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.calculations import (
    daily_average,
    default_forecast_end,
    forecast_daily,
    population_cv,
    reorder_quantity,
    replenishment_quantity,
    saleable_days,
    turnover_days,
    warehouse_turnover_days,
)
from app.models import AnnualGMVTarget, InTransitSnapshot, InventorySnapshot, MonthlyGMV, OutboundRecord, SKU, StatusRule
from app.rules import get_rule_set

ZERO = Decimal("0")


def latest_inventory_rows(db: Session, as_of: date, warehouse: str | None = None):
    conditions = [InventorySnapshot.snapshot_date <= as_of]
    if warehouse:
        conditions.append(InventorySnapshot.warehouse == warehouse)
    latest = (
        select(
            InventorySnapshot.sku_code.label("sku_code"),
            InventorySnapshot.warehouse.label("warehouse"),
            func.max(InventorySnapshot.snapshot_date).label("max_date"),
        )
        .where(*conditions)
        .group_by(InventorySnapshot.sku_code, InventorySnapshot.warehouse)
        .subquery()
    )
    return db.execute(
        select(InventorySnapshot)
        .join(
            latest,
            and_(
                InventorySnapshot.sku_code == latest.c.sku_code,
                InventorySnapshot.warehouse == latest.c.warehouse,
                InventorySnapshot.snapshot_date == latest.c.max_date,
            ),
        )
    ).scalars().all()


def latest_transit_by_sku(db: Session, as_of: date, warehouse: str | None = None) -> dict[str, tuple[Decimal, Decimal]]:
    conditions = [InTransitSnapshot.snapshot_date <= as_of]
    if warehouse:
        conditions.append(InTransitSnapshot.destination_warehouse == warehouse)
    latest = (
        select(
            InTransitSnapshot.sku_code.label("sku_code"),
            InTransitSnapshot.destination_warehouse.label("destination_warehouse"),
            func.max(InTransitSnapshot.snapshot_date).label("max_date"),
        )
        .where(*conditions)
        .group_by(InTransitSnapshot.sku_code, InTransitSnapshot.destination_warehouse)
        .subquery()
    )
    rows = db.execute(
        select(InTransitSnapshot).join(
            latest,
            and_(
                InTransitSnapshot.sku_code == latest.c.sku_code,
                InTransitSnapshot.destination_warehouse == latest.c.destination_warehouse,
                InTransitSnapshot.snapshot_date == latest.c.max_date,
            ),
        )
    ).scalars().all()
    result: dict[str, tuple[Decimal, Decimal]] = defaultdict(lambda: (ZERO, ZERO))
    for row in rows:
        transit, open_order = result[row.sku_code]
        result[row.sku_code] = (
            transit + (row.in_transit_qty if row.is_confirmed else ZERO),
            open_order + row.open_order_qty,
        )
    return dict(result)


def inventory_by_sku(db: Session, as_of: date, warehouse: str | None = None) -> dict[str, Decimal]:
    result: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for row in latest_inventory_rows(db, as_of, warehouse):
        result[row.sku_code] += row.on_hand_qty
    return dict(result)


def daily_outbound_map(db: Session, start: date, end: date, warehouse: str | None = None, sku_codes: list[str] | None = None) -> dict[str, dict[date, Decimal]]:
    conditions = [OutboundRecord.outbound_date >= start, OutboundRecord.outbound_date <= end]
    if warehouse:
        conditions.append(OutboundRecord.warehouse == warehouse)
    if sku_codes:
        conditions.append(OutboundRecord.sku_code.in_(sku_codes))
    rows = db.execute(
        select(OutboundRecord.sku_code, OutboundRecord.outbound_date, func.sum(OutboundRecord.outbound_qty))
        .where(*conditions)
        .group_by(OutboundRecord.sku_code, OutboundRecord.outbound_date)
    ).all()
    result: dict[str, dict[date, Decimal]] = defaultdict(dict)
    for sku, day, qty in rows:
        result[sku][day] = qty or ZERO
    return dict(result)


def window_values(day_map: dict[date, Decimal], cutoff: date, days: int) -> list[Decimal]:
    start = cutoff - timedelta(days=days)
    return [day_map.get(start + timedelta(days=index), ZERO) for index in range(days)]


def _classify_from_rules(rules: list[StatusRule], value: Decimal) -> tuple[str, str]:
    for rule in rules:
        lower_ok = rule.lower_bound is None or value > rule.lower_bound or (rule.lower_inclusive and value == rule.lower_bound)
        upper_ok = rule.upper_bound is None or value < rule.upper_bound or (rule.upper_inclusive and value == rule.upper_bound)
        if lower_ok and upper_ok:
            return rule.status_code, rule.label
    return "exception", "异常值"


def sku_metrics_many(
    db: Session,
    skus: list[SKU],
    period_start: date,
    period_end: date,
    warehouse: str | None = None,
) -> list[dict[str, Any]]:
    if not skus:
        return []

    sku_codes = [sku.sku_code for sku in skus]
    opening_inventory = inventory_by_sku(db, period_start, warehouse)
    closing_inventory = inventory_by_sku(db, period_end, warehouse)
    transit_inventory = latest_transit_by_sku(db, period_end, warehouse)
    outbound_history = daily_outbound_map(
        db,
        period_end - timedelta(days=90),
        period_end - timedelta(days=1),
        warehouse,
        sku_codes,
    )
    period_conditions = [
        OutboundRecord.sku_code.in_(sku_codes),
        OutboundRecord.outbound_date >= period_start,
        OutboundRecord.outbound_date <= period_end,
    ]
    if warehouse:
        period_conditions.append(OutboundRecord.warehouse == warehouse)
    period_outbound = {
        sku_code: quantity or ZERO
        for sku_code, quantity in db.execute(
            select(OutboundRecord.sku_code, func.sum(OutboundRecord.outbound_qty))
            .where(*period_conditions)
            .group_by(OutboundRecord.sku_code)
        ).all()
    }
    status_rows = db.scalars(
        select(StatusRule)
        .where(
            StatusRule.version == "V1.0",
            StatusRule.group_code.in_(["saleable", "turnover"]),
        )
        .order_by(StatusRule.group_code, StatusRule.sort_order)
    ).all()
    status_rules: dict[str, list[StatusRule]] = defaultdict(list)
    for rule in status_rows:
        status_rules[rule.group_code].append(rule)

    period_days = (period_end - period_start).days + 1
    items: list[dict[str, Any]] = []
    for sku in skus:
        on_hand = closing_inventory.get(sku.sku_code, ZERO)
        opening = opening_inventory.get(sku.sku_code, ZERO)
        transit, open_order = transit_inventory.get(sku.sku_code, (ZERO, ZERO))
        outbound = outbound_history.get(sku.sku_code, {})
        values15 = window_values(outbound, period_end, 15)
        values30 = window_values(outbound, period_end, 30)
        values90 = window_values(outbound, period_end, 90)
        avg15 = daily_average(values15, 15)
        avg30 = daily_average(values30, 30)
        saleable = saleable_days(on_hand, transit, avg15)
        saleable_code, saleable_label = (
            _classify_from_rules(status_rules["saleable"], saleable.value)
            if saleable.value is not None
            else (saleable.status_code, saleable.display_value)
        )
        outbound_quantity = period_outbound.get(sku.sku_code, ZERO)
        turnover = turnover_days(opening, on_hand, period_days, outbound_quantity)
        turnover_code, turnover_label = (
            _classify_from_rules(status_rules["turnover"], turnover.value)
            if turnover.value is not None
            else (turnover.status_code, "无动销库存")
        )
        items.append({
            "sku_code": sku.sku_code,
            "sku_name": sku.sku_name,
            "spu_name": sku.spu_name,
            "category": sku.category,
            "supplier_name": sku.supplier_name,
            "inventory_strategy": sku.inventory_strategy,
            "lifecycle": sku.lifecycle,
            "on_hand_qty": on_hand,
            "in_transit_qty": transit,
            "open_order_qty": open_order,
            "avg_15d": avg15,
            "avg_30d": avg30,
            "cv_30d": population_cv(values30).value,
            "cv_90d": population_cv(values90).value,
            "saleable_days": saleable.value,
            "saleable_display": saleable.display_value,
            "saleable_status": saleable_code,
            "saleable_status_label": saleable_label,
            "turnover_days": turnover.value,
            "turnover_display": turnover.display_value,
            "turnover_status": turnover_code,
            "turnover_status_label": turnover_label,
            "period_outbound_qty": outbound_quantity,
            "inventory_value": on_hand * sku.unit_cost,
        })
    return items


def sku_metrics(db: Session, sku: SKU, period_start: date, period_end: date, warehouse: str | None = None) -> dict[str, Any]:
    return sku_metrics_many(db, [sku], period_start, period_end, warehouse)[0]


def warehouse_turnover_metric(db: Session, start: date, end: date, warehouse: str | None = None, sku_codes: list[str] | None = None):
    sku_conditions = [SKU.inventory_strategy != "直发", SKU.is_active.is_(True)]
    if sku_codes is not None:
        sku_conditions.append(SKU.sku_code.in_(sku_codes))
    sku_map = {sku.sku_code: sku for sku in db.scalars(select(SKU).where(*sku_conditions)).all()}
    opening = inventory_by_sku(db, start, warehouse)
    closing = inventory_by_sku(db, end, warehouse)
    opening_value = sum((qty * sku_map[code].unit_cost for code, qty in opening.items() if code in sku_map), ZERO)
    closing_value = sum((qty * sku_map[code].unit_cost for code, qty in closing.items() if code in sku_map), ZERO)
    outbound_value = db.scalar(
        select(func.coalesce(func.sum(OutboundRecord.outbound_qty * SKU.unit_cost), 0))
        .join(SKU, SKU.sku_code == OutboundRecord.sku_code)
        .where(
            SKU.inventory_strategy != "直发",
            *((SKU.sku_code.in_(sku_codes),) if sku_codes is not None else ()),
            OutboundRecord.outbound_date >= start,
            OutboundRecord.outbound_date <= end,
            *((OutboundRecord.warehouse == warehouse,) if warehouse else ()),
        )
    ) or ZERO
    return warehouse_turnover_days(opening_value, closing_value, (end - start).days + 1, outbound_value), closing_value


def stock_rate_proxy(db: Session, start: date, end: date, skus: list[SKU], warehouse: str | None = None) -> Decimal | None:
    if not skus:
        return None
    sku_codes = [sku.sku_code for sku in skus if sku.inventory_strategy != "直发"]
    if not sku_codes:
        return None
    outbound_history = daily_outbound_map(db, end - timedelta(days=30), end, warehouse, sku_codes)
    actual_outbound = db.scalar(
        select(func.coalesce(func.sum(OutboundRecord.outbound_qty), 0)).where(
            OutboundRecord.sku_code.in_(sku_codes),
            OutboundRecord.outbound_date >= start,
            OutboundRecord.outbound_date <= end,
            *((OutboundRecord.warehouse == warehouse,) if warehouse else ()),
        )
    ) or ZERO
    daily_inventory: dict[date, dict[str, Decimal]] = {}
    daily_transit: dict[date, dict[str, tuple[Decimal, Decimal]]] = {}
    cursor = start
    while cursor <= end:
        daily_inventory[cursor] = inventory_by_sku(db, cursor, warehouse)
        daily_transit[cursor] = latest_transit_by_sku(db, cursor, warehouse)
        cursor += timedelta(days=1)

    total_loss = ZERO
    for sku_code in sku_codes:
        day_map = outbound_history.get(sku_code, {})
        avg15 = daily_average(window_values(day_map, end, 15), 15)
        avg30 = daily_average(window_values(day_map, end, 30), 30)
        expected_daily = max(avg15, avg30)
        if expected_daily == 0:
            continue
        shortage_days = 0
        cursor = start
        while cursor <= end:
            on_hand = daily_inventory[cursor].get(sku_code, ZERO)
            transit = daily_transit[cursor].get(sku_code, (ZERO, ZERO))[0]
            if on_hand + transit == 0:
                shortage_days += 1
            cursor += timedelta(days=1)
        total_loss += Decimal(shortage_days) * expected_daily
    theoretical = total_loss + actual_outbound
    return (Decimal("1") - total_loss / theoretical) if theoretical > 0 else None


def seasonal_coefficient(db: Session, year: int, month: int) -> Decimal | None:
    targets = db.execute(select(AnnualGMVTarget.month, AnnualGMVTarget.gmv_target).where(AnnualGMVTarget.year == year)).all()
    if not targets:
        return None
    mapping = dict(targets)
    if month not in mapping:
        return None
    mean = sum((value for _, value in targets), ZERO) / Decimal(len(targets))
    return mapping[month] / mean if mean else None


def replenishment_plan(
    db: Session,
    cutoff: date,
    warehouse: str | None = None,
    *,
    sku_code: str | None = None,
    sku_name: str | None = None,
    category: str | None = None,
    spu: str | None = None,
    supplier: str | None = None,
    lifecycle: str | None = None,
    inventory_strategy: str | None = None,
) -> list[dict[str, Any]]:
    rules = get_rule_set(db)
    conditions = [SKU.is_active.is_(True), SKU.inventory_strategy != "直发"]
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
    items = []
    for sku in skus:
        metrics = sku_metrics(db, sku, cutoff - timedelta(days=29), cutoff, warehouse)
        predicted = forecast_daily(metrics["avg_15d"], metrics["avg_30d"], rules.forecast_weight_15d, rules.forecast_weight_30d)
        rounding_unit = Decimal(sku.package_size or 0) or rules.category_minimums.get(sku.category) or Decimal(sku.moq)
        quantity = replenishment_quantity(rules.replenishment_target_days, predicted, metrics["on_hand_qty"], metrics["in_transit_qty"], rounding_unit, sku.lifecycle)
        post_days = (metrics["on_hand_qty"] + metrics["in_transit_qty"] + quantity) / predicted if predicted > 0 else None
        reason = "产品退市，禁止补货" if sku.lifecycle in {"产品退市", "产品退市（迭代）"} else ("库存覆盖低于目标可售天数" if quantity > 0 else "库存覆盖已达到目标")
        items.append({**metrics, "predicted_daily": predicted, "rounding_unit": rounding_unit, "suggested_replenishment_qty": quantity, "post_replenishment_saleable_days": post_days, "suggestion_reason": reason})
    return items


def reorder_plan(db: Session, run_date: date, end_date: date | None = None, sku_codes: list[str] | None = None) -> list[dict[str, Any]]:
    rules = get_rule_set(db)
    end_date = end_date or default_forecast_end(run_date)
    conditions = [SKU.is_active.is_(True), SKU.inventory_strategy != "直发"]
    if sku_codes:
        conditions.append(SKU.sku_code.in_(sku_codes))
    skus = db.scalars(select(SKU).where(*conditions).order_by(SKU.sku_code)).all()
    items = []
    for sku in skus:
        metrics = sku_metrics(db, sku, run_date - timedelta(days=29), run_date)
        predicted = forecast_daily(metrics["avg_15d"], metrics["avg_30d"], rules.forecast_weight_15d, rules.forecast_weight_30d)
        season = seasonal_coefficient(db, end_date.year, end_date.month)
        remaining_days = max((end_date - run_date).days, 0)
        quantity = None if season is None else reorder_quantity(predicted, remaining_days, season, metrics["on_hand_qty"], metrics["in_transit_qty"], metrics["open_order_qty"], Decimal(sku.moq), sku.lifecycle)
        arrival_date = run_date + timedelta(days=sku.lead_time_days)
        risk = "预计无法在计划期内到货" if arrival_date > end_date else ("缺少年度GMV目标，无法计算季节系数" if season is None else "正常")
        items.append({**metrics, "lead_time_days": sku.lead_time_days, "moq": sku.moq, "forecast_end_date": end_date, "remaining_days": remaining_days, "predicted_daily": predicted, "seasonal_coefficient": season, "predicted_demand": predicted * Decimal(remaining_days) * season if season is not None else None, "suggested_reorder_qty": quantity, "expected_arrival_date": arrival_date, "risk_level": risk})
    return items
