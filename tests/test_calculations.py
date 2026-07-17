from datetime import date
from decimal import Decimal

import pytest

from app.calculations import (
    daily_average,
    default_forecast_end,
    forecast_daily,
    population_cv,
    penetration_rate,
    reorder_quantity,
    replenishment_quantity,
    saleable_days,
    turnover_days,
)


def test_daily_average_uses_fixed_natural_day_denominator() -> None:
    assert daily_average([10, 5], 15) == Decimal("1")


def test_population_cv_not_sample_cv() -> None:
    result = population_cv([0, 2])
    assert result.value == Decimal("1")


def test_population_cv_zero_mean_returns_explicit_state() -> None:
    result = population_cv([0, 0, 0])
    assert result.value is None
    assert result.status_code == "zero_sales"


@pytest.mark.parametrize(
    ("inventory", "expected"),
    [(Decimal("10"), "no_recent_outbound"), (Decimal("0"), "no_inventory_no_outbound")],
)
def test_saleable_days_never_returns_infinity(inventory: Decimal, expected: str) -> None:
    result = saleable_days(inventory, Decimal("0"), Decimal("0"))
    assert result.value is None
    assert result.status_code == expected


def test_turnover_zero_outbound_is_no_movement() -> None:
    result = turnover_days(Decimal("10"), Decimal("20"), 30, Decimal("0"))
    assert result.value is None
    assert result.display_value == "/"
    assert result.status_code == "no_movement"


def test_penetration_rate_uses_consignment_share() -> None:
    result = penetration_rate(Decimal("20"), Decimal("80"))
    assert result.value == Decimal("0.75")
    assert result.display_value == "75.0%"


def test_penetration_rate_zero_outbound_is_data_insufficient() -> None:
    result = penetration_rate(Decimal("0"), Decimal("0"))
    assert result.value is None
    assert result.status_code == "data_insufficient"


def test_forecast_daily_uses_confirmed_weighted_sum() -> None:
    result = forecast_daily(Decimal("10"), Decimal("20"), Decimal("0.6"), Decimal("0.4"))
    assert result == Decimal("14.0")


def test_retired_product_cannot_be_replenished() -> None:
    result = replenishment_quantity(Decimal("15"), Decimal("10"), Decimal("0"), Decimal("0"), Decimal("5"), "产品退市")
    assert result == 0


def test_replenishment_rounds_up_to_selected_unit() -> None:
    result = replenishment_quantity(Decimal("15"), Decimal("2"), Decimal("3"), Decimal("0"), Decimal("5"), "常规在售")
    assert result == Decimal("30")


def test_seasonal_coefficient_multiplies_demand_before_inventory_deduction() -> None:
    result = reorder_quantity(
        predicted_daily=Decimal("2"), remaining_days=10, seasonal_coefficient=Decimal("1.5"),
        on_hand=Decimal("10"), in_transit=Decimal("0"), open_order=Decimal("0"), moq=Decimal("5"), lifecycle="常规在售",
    )
    assert result == Decimal("20")


def test_default_forecast_end_is_end_of_second_following_month() -> None:
    assert default_forecast_end(date(2026, 7, 15)) == date(2026, 9, 30)
    assert default_forecast_end(date(2026, 11, 8)) == date(2027, 1, 31)
