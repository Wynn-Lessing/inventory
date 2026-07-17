"""Pure business calculations. Thresholds and parameters are provided by the rule repository."""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING
from math import sqrt
from typing import Iterable

ZERO = Decimal("0")


@dataclass(frozen=True)
class CalculationResult:
    value: Decimal | None
    display_value: str
    status_code: str


def as_decimal(value: Decimal | int | float | str) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def daily_average(values: Iterable[Decimal | int | float], window_days: int) -> Decimal:
    if window_days <= 0:
        raise ValueError("window_days must be positive")
    return sum((as_decimal(value) for value in values), ZERO) / Decimal(window_days)


def population_cv(values: Iterable[Decimal | int | float]) -> CalculationResult:
    points = [as_decimal(value) for value in values]
    if not points:
        return CalculationResult(None, "—", "data_insufficient")
    mean = sum(points, ZERO) / Decimal(len(points))
    if mean == 0:
        return CalculationResult(None, "—", "zero_sales")
    variance = sum(((point - mean) ** 2 for point in points), ZERO) / Decimal(len(points))
    value = Decimal(str(sqrt(float(variance)))) / mean
    return CalculationResult(value, format_decimal(value), "normal")


def sales_trend(avg_15d: Decimal, avg_30d: Decimal) -> CalculationResult:
    if avg_30d == 0:
        return CalculationResult(None, "—", "zero_sales")
    value = (avg_15d - avg_30d) / avg_30d
    return CalculationResult(value, f"{(value * 100):.1f}%", "normal")


def saleable_days(on_hand: Decimal, in_transit: Decimal, avg_15d: Decimal) -> CalculationResult:
    inventory = on_hand + in_transit
    if avg_15d == 0 and inventory > 0:
        return CalculationResult(None, "无近期出库", "no_recent_outbound")
    if avg_15d == 0 and inventory == 0:
        return CalculationResult(None, "无库存无出库", "no_inventory_no_outbound")
    value = inventory / avg_15d
    return CalculationResult(value, format_decimal(value, 1), "normal")


def turnover_days(
    opening_inventory: Decimal,
    closing_inventory: Decimal,
    period_days: int,
    outbound_qty: Decimal,
) -> CalculationResult:
    if period_days <= 0:
        raise ValueError("period_days must be positive")
    if outbound_qty == 0:
        return CalculationResult(None, "/", "no_movement")
    value = ((opening_inventory + closing_inventory) / Decimal("2")) * Decimal(period_days) / outbound_qty
    return CalculationResult(value, format_decimal(value, 1), "normal")


def warehouse_turnover_days(
    opening_value: Decimal,
    closing_value: Decimal,
    period_days: int,
    outbound_value: Decimal,
) -> CalculationResult:
    if outbound_value == 0:
        return CalculationResult(None, "/", "no_movement")
    value = ((opening_value + closing_value) / Decimal("2")) * Decimal(period_days) / outbound_value
    return CalculationResult(value, format_decimal(value, 1), "normal")


def penetration_rate(consignment_outbound_qty: Decimal, all_warehouse_outbound_qty: Decimal) -> CalculationResult:
    """Calculate whole-warehouse penetration from the confirmed consignment-warehouse rule."""
    if all_warehouse_outbound_qty == 0:
        return CalculationResult(None, "数据不足", "data_insufficient")
    value = Decimal("1") - consignment_outbound_qty / all_warehouse_outbound_qty
    return CalculationResult(value, f"{value * Decimal('100'):.1f}%", "normal")


def forecast_daily(avg_15d: Decimal, avg_30d: Decimal, weight_15d: Decimal, weight_30d: Decimal) -> Decimal:
    if weight_15d < 0 or weight_30d < 0:
        raise ValueError("weights must be non-negative")
    if weight_15d + weight_30d == 0:
        raise ValueError("weight sum cannot be zero")
    return avg_15d * weight_15d + avg_30d * weight_30d


def round_up_to_unit(quantity: Decimal, unit: Decimal) -> Decimal:
    if quantity <= 0:
        return ZERO
    if unit <= 0:
        raise ValueError("rounding unit must be positive")
    return (quantity / unit).to_integral_value(rounding=ROUND_CEILING) * unit


def replenishment_quantity(
    target_days: Decimal,
    predicted_daily: Decimal,
    on_hand: Decimal,
    in_transit: Decimal,
    rounding_unit: Decimal,
    lifecycle: str,
) -> Decimal:
    if lifecycle in {"产品退市", "产品退市（迭代）"}:
        return ZERO
    base = max(target_days * predicted_daily - on_hand - in_transit, ZERO)
    return round_up_to_unit(base, rounding_unit)


def reorder_quantity(
    predicted_daily: Decimal,
    remaining_days: int,
    seasonal_coefficient: Decimal,
    on_hand: Decimal,
    in_transit: Decimal,
    open_order: Decimal,
    moq: Decimal,
    lifecycle: str,
) -> Decimal:
    if lifecycle in {"产品退市", "产品退市（迭代）"}:
        return ZERO
    predicted_demand = predicted_daily * Decimal(max(remaining_days, 0)) * seasonal_coefficient
    base = max(predicted_demand - on_hand - in_transit - open_order, ZERO)
    return round_up_to_unit(base, moq)


def default_forecast_end(run_date: date) -> date:
    month_index = run_date.year * 12 + (run_date.month - 1) + 2
    target_year, target_month_zero = divmod(month_index, 12)
    first_of_following = date(target_year, target_month_zero + 1, 1)
    if target_month_zero == 11:
        first_of_following = date(target_year + 1, 1, 1)
    else:
        first_of_following = date(target_year, target_month_zero + 2, 1)
    return first_of_following - timedelta(days=1)


def format_decimal(value: Decimal, places: int = 2) -> str:
    return f"{value:.{places}f}"
