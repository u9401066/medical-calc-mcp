"""Synthetic arithmetic fixtures at one plane. No patient labels or device calibration."""

import math
from typing import Any

import pytest
from mcp import Client
from starlette.testclient import TestClient

from src.domain.services.calculators import CardiacOutputTraceCalculator, CardiacOutputWindowCalculator
from src.domain.services.param_matcher import generate_param_template
from src.infrastructure.api.server import app
from src.infrastructure.mcp.server import MedicalCalculatorServer

BEATS: dict[str, Any] = {"interval_seconds": [0.5, 1.0], "volume_ml": [30, 90], "interval_kind": "complete_rr", "volume_kind": "net"}
TRACE: dict[str, Any] = {"time_seconds": [0, 1, 3], "flow_ml_per_second": [-100, 100, 0], "start_seconds": 0.25, "end_seconds": 2, "volume_kind": "net"}


def test_time_weighting_and_counting_zero_beats() -> None:
    calc = CardiacOutputWindowCalculator()
    result = calc.calculate(**BEATS)
    assert result.value == pytest.approx(4.8)
    assert str(result.unit) == "L/min"
    assert result.calculation_details == dict(
        interval_kind="complete_rr", volume_kind="net", interval_count=2, duration_seconds=1.5, total_volume_ml=120, heart_rate_per_min=80, mean_stroke_ml=60
    )
    # Neither the unweighted mean of per-beat rates nor the product of two
    # unweighted beat means is the time average in this example.
    assert result.value not in (4.5, 5.4)
    second = calc.calculate([0.5, 1.5], [70, 70], "complete_rr", "forward")
    assert second.value == pytest.approx(4.2)
    zero = calc.calculate([1, 1, 1], [0, 60, 0], "complete_rr", "forward")
    assert zero.value == pytest.approx(1.2)
    assert zero.calculation_details and zero.calculation_details["heart_rate_per_min"] == 60
    assert calc.calculate([1], [0], "complete_rr", "forward").value == 0


def test_partial_bins_have_no_beat_summaries() -> None:
    # Same 1.5 s partition as the independent arithmetic example.
    result = CardiacOutputWindowCalculator().calculate([0.9, 0.1, 0.5], [120, 4, -10], "time_bins", "net")
    assert result.value == pytest.approx(4.56)
    assert result.calculation_details and result.calculation_details["total_volume_ml"] == 114
    assert set(result.calculation_details).isdisjoint({"heart_rate_per_min", "mean_stroke_ml"})
    assert CardiacOutputWindowCalculator().calculate([0.5], [-10], "time_bins", "net").value == pytest.approx(-1.2)


@pytest.mark.parametrize(
    "bad",
    [
        {"interval_seconds": []},
        {"interval_seconds": [1, 0]},
        {"volume_ml": [1]},
        {"volume_ml": [float("nan"), 1]},
        {"volume_ml": [0, math.inf]},
        {"volume_ml": [1, False]},
        {"volume_ml": [0, None]},
        {"interval_kind": "regular"},
        {"volume_kind": "guess"},
        {"volume_ml": [30, -10], "volume_kind": "forward"},
        {"interval_seconds": ["1", 1]},
        {"interval_seconds": [1] * 4097, "volume_ml": [1] * 4097},
        {"volume_ml": [10**400, 1]},
        {"interval_seconds": [1e308, 1e308]},
        {"interval_seconds": [1e-321, 1e-322]},
        {"volume_ml": [1e-323, 0]},
        {"volume_ml": [1e-307, 0]},  # Nonzero total, subnormal output in L/min.
        {"volume_ml": [2**53 + 1, -(2**53)]},  # The true 1 mL difference would round to zero.
    ],
)
def test_invalid_bins(bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        CardiacOutputWindowCalculator().calculate(**(BEATS | bad))


def test_signed_trace_clips_edges_and_splits_crossings() -> None:
    calc = CardiacOutputTraceCalculator()
    result = calc.calculate(**TRACE)
    # [0.25,0.5] reverse triangle 6.25, [0.5,1] forward 25, [1,2] forward 75.
    assert result.value == pytest.approx(93.75 * 0.06 / 1.75)
    assert result.calculation_details == dict(
        interval_kind="piecewise_linear",
        volume_kind="net",
        start_seconds=0.25,
        end_seconds=2,
        duration_seconds=1.75,
        segments_used=2,
        forward_ml=100,
        reverse_ml=pytest.approx(6.25, abs=1e-12, rel=0),
        net_ml=93.75,
        total_volume_ml=93.75,
    )
    assert calc.calculate(**(TRACE | {"volume_kind": "forward"})).value == pytest.approx(100 * 0.06 / 1.75)
    assert calc.calculate([0, 1], [100, -100], 0, 1, "net").value == 0
    assert calc.calculate([0, 1], [100, -100], 0, 1, "forward").value == pytest.approx(1.5)
    assert calc.calculate([-1, 2], [-15, -15], 0, 1, "forward").value == 0
    assert calc.calculate([0, 0.5, 1.5], [40, 80, 100], 0, 1.5, "net").value == pytest.approx(4.8)


@pytest.mark.parametrize(
    "bad",
    [
        {"time_seconds": [0, 1, 1]},
        {"time_seconds": [0, 2, 1]},
        {"flow_ml_per_second": [1, 2]},
        {"time_seconds": [0, 1, math.nan]},
        {"start_seconds": -1},
        {"end_seconds": 4},
        {"start_seconds": False},
        {"end_seconds": 0.25},
        {"flow_ml_per_second": [0, None, 0]},
        {"time_seconds": [0], "flow_ml_per_second": [0]},
        {"flow_ml_per_second": [1e308, -1e308, 0], "start_seconds": 0},
    ],
)
def test_invalid_trace(bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        CardiacOutputTraceCalculator().calculate(**(TRACE | bad))


@pytest.mark.parametrize(
    ("times", "flow", "start", "end", "message"),
    [
        ([0, 1], [0.4, 0.4], 0, math.ulp(0.0), "Window endpoints"),
        ([0, 1e-200], [1e-200, 1e-200], 0, 1e-200, "Forward volume"),
        ([0, 1], [-1e-200, 100], 0, 1, "Reverse volume"),
        ([0, 1], [1e-200, -100], 0, 1, "Forward volume"),
        ([-1e20, 1], [1e20, 0], 0, 1, "Clipped time boundaries"),
        ([-1e20, 1], [1e20, 0], -1e20, 0, "Clipped time boundaries"),
        ([-(2**1023), 2**1023], [1, 1], 0, 1, "Sample spacing"),
        ([0, 2], [1e308, 1e308], 0, 2, "Forward volume"),
    ],
)
def test_unrepresentable_trace(times: list[float], flow: list[float], start: float, end: float, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        CardiacOutputTraceCalculator().calculate(times, flow, start, end, "net")


def test_narrow_resolved_window_and_true_zeroes() -> None:
    calc = CardiacOutputTraceCalculator()
    end = math.nextafter(0.5, 1.0)
    assert calc.calculate([0, 1], [80, 80], 0.5, end, "net").value == pytest.approx(4.8)
    assert calc.calculate([0, 1], [0, 0], 0.5, end, "forward").value == 0
    assert calc.calculate([0, 1], [-100, 100], 0, 0.5, "forward").value == 0
    assert CardiacOutputWindowCalculator().calculate([0.5, 0.5], [30, -30], "time_bins", "net").value == 0


async def test_cardio_schema_and_template() -> None:
    template = generate_param_template(CardiacOutputWindowCalculator())
    assert "array of number" in template["interval_seconds"]
    assert "complete_rr" in template["interval_kind"]
    async with Client(MedicalCalculatorServer().mcp) as client:
        for sources in (True, False):
            resp = await client.call_tool("get_tool_schema", {"tool_id": "cardiac_output_window", "include_param_sources": sources})
            data = resp.structured_content
            assert data and data["formula_source_type"] == "derived"
            schemas = data["param_schemas"]
            assert schemas["volume_ml"]["type"] == "array"
            assert schemas["volume_ml"]["unit"] == "mL"
            assert schemas["interval_seconds"]["items"]["exclusiveMinimum"] == 0
            assert schemas["volume_kind"]["enum"] == ["net", "forward"]


@pytest.mark.parametrize(
    ("name", "params", "value"),
    [
        ("cardiac_output_window", BEATS, 4.8),
        ("cardiac_output_trace", TRACE, 93.75 * 0.06 / 1.75),
        ("cardiac_output_window", BEATS | {"volume_l": [1, 2]}, None),
        ("cardiac_output_window", {**{k: v for k, v in BEATS.items() if k != "volume_ml"}, "volume_l": [1, 2]}, None),
        ("cardiac_output_trace", TRACE | {"start_seconds": -1}, None),
        (
            "cardiac_output_trace",
            TRACE | {"time_seconds": [0, 1e-200], "flow_ml_per_second": [1e-200, 1e-200], "start_seconds": 0, "end_seconds": 1e-200},
            None,
        ),
        ("cardiac_output_window", BEATS | {"volume_ml": [None, 90]}, None),
    ],
)
async def test_cardio_mcp_rest_parity(name: str, params: dict[str, Any], value: float | None) -> None:
    with TestClient(app) as http:
        data = http.post(f"/api/v1/calculate/{name}", json={"params": params}).json()
    async with Client(MedicalCalculatorServer().mcp) as client:
        resp = await client.call_tool("calculate", {"tool_id": name, "params": params})
        mcp = resp.structured_content
    assert mcp and mcp["success"] is data["success"] is (value is not None)
    if value is None:
        assert data["error"] and mcp["error"]
        return
    assert data["result"]["unit"] == mcp["unit"] == "L/min"
    assert data["result"]["component_scores"] == mcp["component_scores"]
    assert data["result"]["value"] == mcp["result"] == pytest.approx(value)
    assert {r["pmid"] for r in mcp["references"]} == {"29262215", "9316536"}
