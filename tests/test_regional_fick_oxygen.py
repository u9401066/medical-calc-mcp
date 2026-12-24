"""Regional steady-flow oxygen accounting, measurement eligibility and published means."""

import asyncio
import json
from typing import Any

import pytest
from mcp import Client

from scripts.regional_fick_aggregates import review
from scripts.regional_fick_readback import read
from src.domain.services.calculators import CALCULATORS, RegionalFickOxygenCalculator
from src.domain.value_objects.units import Unit
from src.infrastructure.mcp.server import MedicalCalculatorServer

BED: dict[str, Any] = {"flow_l_min": 0.75, "arterial_ml_dl": 20, "venous_ml_dl": 14, "basis": "matched_regional_steady_state"}


def test_pair_and_unit_conversion() -> None:
    calc = RegionalFickOxygenCalculator()
    assert type(calc) in CALCULATORS
    assert calc.metadata.validation_status == "needs_review"
    assert calc.references[0].doi == "10.1113/JP289216"
    assert set(calc.get_input_schema()["properties"]) == set(BED)
    assert calc.get_input_schema()["additionalProperties"] is False
    r = calc.calculate(**BED)
    # Independently count oxygen in 750 mL = 7.5 decilitres of blood.
    assert r.value == 45 and r.unit == Unit.ML_STPD_MIN
    assert r.calculation_details == dict(delivery_ml_min=150, venous_return_ml_min=105, av_difference_ml_dl=6, extraction_fraction=0.3)
    assert r.raw_inputs == BED
    close = calc.calculate(**(BED | dict(venous_ml_dl=19.999999999)))
    assert close.value == 7.5e-9


@pytest.mark.parametrize("flow,arterial,venous,uptake,extraction", [(1e-6, 1e-6, 0, 1e-11, 1), (50, 50, 50, 0, 0), (1, 18, 13.5, 45, 0.25)])
def test_extremes_and_oxygen_balance(flow: float, arterial: float, venous: float, uptake: float, extraction: float) -> None:
    r = RegionalFickOxygenCalculator().calculate(flow, arterial, venous, "matched_regional_steady_state")
    details = r.calculation_details
    assert details and r.value == uptake
    assert details["extraction_fraction"] == extraction
    assert details["delivery_ml_min"] == r.value + details["venous_return_ml_min"]


@pytest.mark.parametrize(
    "invalid",
    [
        {"basis": "unsteady"},
        {"basis": "mixed_venous"},
        {"basis": "NIRS"},
        {"flow_l_min": 0},
        {"flow_l_min": 0.0000009},
        {"flow_l_min": 50.01},
        {"flow_l_min": True},
        {"arterial_ml_dl": -1},
        {"arterial_ml_dl": 0},
        {"arterial_ml_dl": 51},
        {"arterial_ml_dl": "20"},
        {"venous_ml_dl": 20.001},
        {"venous_ml_dl": -0.01},
        {"venous_ml_dl": None},
        {"venous_ml_dl": float("nan")},
        {"arterial_ml_dl": float("inf")},
    ],
)
def test_invalid_pair(invalid: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        RegionalFickOxygenCalculator().calculate(**(BED | invalid))


def test_mcp_readback_preserves_zero_and_shared_delivery() -> None:
    requests = [BED, BED | {"venous_ml_dl": 18}, BED | {"venous_ml_dl": 20}]
    data = asyncio.run(read(json.dumps(requests).encode()))
    assert data["formula_version"] == "regional-fick-v1"
    assert [w["delivery_ml_min"] for w in data["windows"]] == [150] * 3
    assert [w["uptake_ml_min"] for w in data["windows"]] == [45, 15, 0]
    assert [w["extraction_fraction"] for w in data["windows"]] == [0.3, 0.1, 0]
    with pytest.raises(ValueError):
        asyncio.run(read(json.dumps([BED | {"MAP": 88}]).encode()))


def test_missing_and_ineligible_sources_rejected_by_mcp() -> None:
    async def check() -> None:
        missing = {key: value for key, value in BED.items() if key != "venous_ml_dl"}
        async with Client(MedicalCalculatorServer().mcp) as client:
            for data in [missing, BED | {"basis": "unmatched"}, BED | {"flow_l_min": False}, BED | {"venous_ml_dl": 21}]:
                packet = await client.call_tool("calculate", {"tool_id": "regional_fick_oxygen", "params": data})
                reply = packet.structured_content
                assert reply and reply["success"] is False and reply.get("result") is None

    asyncio.run(check())


def test_discrepancies_in_published_group_products_are_retained() -> None:
    data = review()
    assert data["scope"] == "published-group-means"
    assert data["doi"] == "10.1113/JP289216"
    rows = data["rows"]
    assert [row["condition"] for row in rows] == ["baseline", "passive_4", "passive_8", "active_4", "active_8"]
    assert [row["delivery"]["absolute_gap_ml_min"] for row in rows] == [0.226, 0.261, 0.514, 0.164, 1.264]
    assert [row["uptake"]["absolute_gap_ml_min"] for row in rows] == [0.585, 0.664, 0.812, 0.344, 0.926]
    assert [row["delivery"]["exceeds_rounding"] for row in rows] == [False] * 4 + [True]
    assert all(row["uptake"]["exceeds_rounding"] for row in rows)
    assert not any(row[key]["exceeds_conditional_bound"] for row in rows for key in ("delivery", "uptake"))
