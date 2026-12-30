"""Independent hand calculations and invalid measurement guards."""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from mcp import Client

from scripts.hydraulic_power_readback import read
from src.domain.services.calculators import CALCULATORS, HydraulicPowerWindowCalculator
from src.domain.value_objects.units import Unit
from src.infrastructure.mcp.server import MedicalCalculatorServer

PAIRED: dict[str, Any] = {
    "pressure_edges_s": [0, 1, 4],
    "flow_edges_s": [0, 1, 4],
    "delta_pressure_mmhg": [100, 60],
    "flow_l_min": [2, 6],
    "basis": "synchronized_same_site_piecewise_constant",
}


def test_unequal_bins_signed_covariance_and_split_invariance() -> None:
    calc = HydraulicPowerWindowCalculator()
    assert type(calc) in CALCULATORS and calc.metadata.validation_status == "needs_review"
    assert calc.get_input_schema()["additionalProperties"] is False
    assert calc.references[0].pmid == "41866824"
    result = calc.calculate(**PAIRED)
    # 1 s of 200 plus 3 s of 360 -> 320, product of means 70 × 5 = 350.
    assert result.unit == Unit.WATT
    assert result.value == pytest.approx(320 * 133.322387415 / 60000)
    assert result.calculation_details == dict(
        mean_delta_pressure_mmhg=70,
        mean_flow_l_min=5,
        product_of_means_w=pytest.approx(350 * 133.322387415 / 60000),
        covariance_w=pytest.approx(-30 * 133.322387415 / 60000),
        energy_j=pytest.approx(result.value * 4),
        duration_seconds=4,
        interval_count=2,
    )
    edges = [9, 10, 11, 13]
    split = calc.calculate(edges, edges, [100, 60, 60], [2, 6, 6], PAIRED["basis"])
    assert split.value == result.value


def test_signed_work_and_cancellation() -> None:
    calc = HydraulicPowerWindowCalculator()
    for pressure, flow, power in [(1, 0, 0), (0, 1, 0), (1, -60, -0.133322387415), (-1, -60, 0.133322387415)]:
        result = calc.calculate([0, 1], [0, 1], [pressure], [flow], PAIRED["basis"])
        assert result.value == power and result.calculation_details and result.calculation_details["covariance_w"] == 0
    tiny = calc.calculate([0, 1, 2], [0, 1, 2], [80.00000001, 80], [5.00000001, 5], PAIRED["basis"])
    assert tiny.calculation_details and tiny.calculation_details["covariance_w"] == pytest.approx(5.555099475625e-20, abs=1e-30)


@pytest.mark.parametrize(
    "invalid",
    [
        {"basis": "interpolated"},
        {"pressure_edges_s": [0, 2, 4]},
        {"flow_edges_s": [1, 2, 5]},
        {"pressure_edges_s": [0, 1, 1], "flow_edges_s": [0, 1, 1]},
        {"pressure_edges_s": [0, 4, 1], "flow_edges_s": [0, 4, 1]},
        {"flow_l_min": [5]},
        {"delta_pressure_mmhg": []},
        {"flow_l_min": [None, 3]},
        {"flow_l_min": [True, 1]},
        {"delta_pressure_mmhg": [float("nan"), 9]},
        {"pressure_edges_s": ["0", 1, 4]},
        {"flow_l_min": [1, float("inf")]},
        {"delta_pressure_mmhg": [sys.float_info.max, 1], "flow_l_min": [sys.float_info.max, 1]},
        {"delta_pressure_mmhg": [1e-300, 0], "flow_l_min": [1e-300, 0]},
        {"flow_l_min": [1] * 4097},
    ],
)
def test_reject_unsupported_window(invalid: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        HydraulicPowerWindowCalculator().calculate(**(PAIRED | invalid))


def test_mcp_accepts_both_covariance_signs_and_zero() -> None:
    result = asyncio.run(read(Path("examples/hydraulic-power.json").read_bytes()))
    assert result["formula_version"] == "hydraulic-power-v1"
    rows = result["windows"]
    assert [r["mean_power_w"] for r in rows] == [0.8888159161, 0.933256711905, 0.844375120295, 0.8888159161]
    assert [r["covariance_w"] for r in rows] == [0, 0.044440795805, -0.044440795805, 0]
    assert all(r["product_of_means_w"] == 0.8888159161 for r in rows)
    with pytest.raises(ValueError):
        asyncio.run(read(json.dumps([PAIRED | {"clinical_cpo": 1}]).encode()))


def test_mcp_rejects_missing_or_unmatched_measurements() -> None:
    async def check() -> None:
        missing = {k: v for k, v in PAIRED.items() if k != "flow_l_min"}
        async with Client(MedicalCalculatorServer().mcp) as client:
            for data in (missing, PAIRED | {"flow_edges_s": [0, 2, 4]}, PAIRED | {"basis": "unconfirmed"}, PAIRED | {"flow_l_min": [False, 2]}):
                packet = await client.call_tool("calculate", {"tool_id": "hydraulic_power_window", "params": data})
                reply = packet.structured_content
                assert reply and reply["success"] is False and reply.get("result") is None

    asyncio.run(check())
