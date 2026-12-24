"""Review the collection boundary separately from the existing staging tool."""

import asyncio
import json
from typing import Any

import pytest

from scripts.urine_readback import read
from src.domain.services.calculators import CALCULATORS, KdigoAkiCalculator, TimedUrineOutputCalculator
from src.domain.value_objects.units import Unit

BAG: dict[str, Any] = {
    "start_ml": 120,
    "end_ml": 45,
    "emptied_ml": 300,
    "window_seconds": 10800,
    "weight_kg": 75,
    "basis": "complete_uncontaminated_collection",
}


def test_window_not_a_stage() -> None:
    calc = TimedUrineOutputCalculator()
    assert type(calc) in CALCULATORS
    assert calc.metadata.validation_status == "needs_review"
    r = calc.calculate(**BAG)
    assert (r.value, r.unit) == (1, Unit.ML_KG_H)
    assert r.calculation_details == dict(collected_ml=225, collected_ml_hour=75, window_seconds=10800, weight_kg=75)
    assert calc.calculate(**(BAG | dict(window_seconds=5400))).value == 2
    assert calc.calculate(**(BAG | dict(start_ml=0.3, end_ml=0.1, emptied_ml=0.2))).value == 0


@pytest.mark.parametrize(
    "bad",
    [
        {"start_ml": -1},
        {"end_ml": float("nan")},
        {"end_ml": True},
        {"emptied_ml": 74},
        {"weight_kg": 0},
        {"weight_kg": float("inf")},
        {"window_seconds": 0},
        {"window_seconds": 604801},
        {"basis": "irrigated"},
        {"basis": "partial"},
        {"basis": "renal_production"},
    ],
)
def test_no_guesses(bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        TimedUrineOutputCalculator().calculate(**(BAG | bad))


def test_mcp_window_and_zero() -> None:
    data = [BAG, BAG | dict(start_ml=0, end_ml=0, emptied_ml=0, window_seconds=11)]
    packets = asyncio.run(read(json.dumps(data).encode()))
    assert packets["windows"][0]["collected_ml_kg_h"] == 1
    assert packets["windows"][1] == dict(collected_ml_kg_h=0, collected_ml=0, collected_ml_hour=0, window_seconds=11, weight_kg=75)
    for raw in [b'[{"basis":"a","basis":"b"}]', b"[{}]", json.dumps([BAG | {"note": "not allowed"}]).encode()]:
        with pytest.raises(ValueError):
            asyncio.run(read(raw))


def test_kdigo_display_preserves_zero_and_identifies_the_existing_near_zero_proxy() -> None:
    calc = KdigoAkiCalculator()
    incomplete = calc.calculate(current_creatinine=1, urine_output_ml_kg_h=0)
    assert incomplete.calculation_details["Urine Output"] == "0 mL/kg/h (duration unknown)"
    assert incomplete.calculation_details["UO-based Stage"] == "Insufficient urine data"
    r = calc.calculate(current_creatinine=1, urine_output_ml_kg_h=0, urine_output_duration_hours=12, creatinine_increase_48h=0)
    assert r.value == 3 and r.calculation_details["Urine Output"] == "0 mL/kg/h × 12h"
    assert r.calculation_details["48h Creatinine Increase"] == "+0 mg/dL"
    low = calc.calculate(current_creatinine=1, urine_output_ml_kg_h=0.05, urine_output_duration_hours=14)
    assert "proxy" in low.calculation_details["Anuria assumption"]
