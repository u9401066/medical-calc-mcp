"""Unit, transport, and rejection checks for Weir arithmetic."""

import asyncio
import json
from typing import Any

import pytest

from scripts.weir_readback import read
from src.domain.services.calculators import CALCULATORS, WeirCalorimetryCalculator
from src.domain.value_objects.units import Unit

SAMPLE: dict[str, Any] = {"vo2_ml_stpd_min": 250, "vco2_ml_stpd_min": 200, "window_seconds": 600, "basis": "same_steady_window"}


def test_matched_gas_means() -> None:
    calculator = WeirCalorimetryCalculator()
    assert WeirCalorimetryCalculator in CALCULATORS
    assert calculator.metadata.validation_status == "needs_review"
    result = calculator.calculate(**SAMPLE)
    assert result.value == pytest.approx(1737.288)
    assert result.unit == Unit.KCAL_DAY
    assert result.calculation_details == pytest.approx({"window_seconds": 600, "energy_in_window_kcal": 12.0645, "respiratory_exchange_ratio": 0.8})
    other = calculator.calculate(**(SAMPLE | {"window_seconds": 300}))
    assert other.value == result.value
    assert other.calculation_details and other.calculation_details["energy_in_window_kcal"] == pytest.approx(6.03225)
    assert calculator.references[0].pmid == "15394301"


@pytest.mark.parametrize(
    "field,value",
    [
        ("basis", "instant"),
        ("window_seconds", 0),
        ("vo2_ml_stpd_min", 0.25),
        ("vco2_ml_stpd_min", None),
        ("vo2_ml_stpd_min", False),
        ("vco2_ml_stpd_min", float("inf")),
        ("window_seconds", 86401),
    ],
)
def test_reject_bad_conditions(field: str, value: Any) -> None:
    with pytest.raises(ValueError):
        WeirCalorimetryCalculator().calculate(**(SAMPLE | {field: value}))


def test_mcp_preserves_means_and_window() -> None:
    reply = asyncio.run(read(json.dumps([SAMPLE, SAMPLE | {"vo2_ml_stpd_min": 300, "vco2_ml_stpd_min": 240}]).encode()))
    assert reply["windows"][0]["kcal_day"] == pytest.approx(1737.288)
    assert reply["windows"][1]["kcal_day"] == pytest.approx(2084.7456)
    for raw in [b'[{"basis":"missing"}]', json.dumps([SAMPLE | {"weight": 70}]).encode(), b'[{"basis":"A","basis":"B"}]']:
        with pytest.raises(ValueError):
            asyncio.run(read(raw))
