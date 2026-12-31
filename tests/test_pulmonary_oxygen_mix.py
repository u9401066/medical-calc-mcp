"""Hand-computed parallel stream checks, inverse limitations and MCP readback."""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from mcp import Client

from scripts.oxygen_mix_readback import read
from src.domain.services.calculators import CALCULATORS, PulmonaryOxygenMixCalculator
from src.domain.value_objects.units import Unit
from src.infrastructure.mcp.server import MedicalCalculatorServer

RAW = Path("examples/pulmonary-oxygen-mix.json").read_bytes()
CASE: dict[str, Any] = json.loads(RAW)[0]


def test_flow_weighted_content_is_not_delivery() -> None:
    calc = PulmonaryOxygenMixCalculator()
    assert type(calc) in CALCULATORS and calc.metadata.validation_status == "needs_review"
    assert calc.references[0].pmid == "38449055"
    assert calc.get_input_schema()["additionalProperties"] is False
    # 3 L/min at 20 and 1 L/min at 12 deliver 600 + 120. At the supplied 17, delivery is 680.
    result = calc.calculate(**(CASE | {"arterial_ml_dl": 17}))
    assert result.value == 18 and result.unit == Unit.ML_STPD_DL
    assert result.calculation_details == {
        "delivery_ml_min": 680,
        "predicted_delivery_ml_min": 720,
        "inferred_shunt_fraction": 3 / 8,
        "extraction_fraction": 5 / 17,
        "gradient_ml_dl": 8,
        "residual_ml_dl": -1,
        "inverse_status": "identified",
    }


@pytest.mark.parametrize("fraction,content", [(0, 20), (1, 12), (0.5, 16)])
def test_endpoints_and_recovery(fraction: float, content: float) -> None:
    r = PulmonaryOxygenMixCalculator().calculate(**(CASE | {"shunt_fraction": fraction, "arterial_ml_dl": content}))
    assert r.calculation_details and r.value == content
    assert r.calculation_details["inferred_shunt_fraction"] == fraction


@pytest.mark.parametrize(
    "venous,arterial,status",
    [
        (20, 20, "unresolved_gradient"),
        (19.99, 20, "unresolved_gradient"),
        (19.991, 19.997, "unresolved_gradient"),
        (19.989, 20, "identified"),
        (12, 11, "incompatible_contents"),
        (12, 21, "incompatible_contents"),
    ],
)
def test_refuse_unidentified_inverse_without_clipping(venous: float, arterial: float, status: str) -> None:
    d = PulmonaryOxygenMixCalculator().calculate(**(CASE | {"venous_ml_dl": venous, "arterial_ml_dl": arterial})).calculation_details
    assert d and d["inverse_status"] == status
    assert (d["inferred_shunt_fraction"] is None) == (status != "identified")
    assert (d["extraction_fraction"] is None) == (venous > arterial)


@pytest.mark.parametrize(
    "invalid",
    [
        {"basis": "delayed_systemic_pool"},
        {"basis": None},
        {"flow_l_min": True},
        {"flow_l_min": 0},
        {"shunt_fraction": -0.001},
        {"shunt_fraction": 25},
        {"arterial_ml_dl": 98},
        {"venous_ml_dl": 21},
        {"arterial_ml_dl": 0},
        {"venous_ml_dl": None},
        {"capillary_ml_dl": "20"},
        {"resolution_ml_dl": 0},
        {"resolution_ml_dl": float("nan")},
        {"flow_l_min": float("inf")},
    ],
)
def test_reject_out_of_scope(invalid: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        PulmonaryOxygenMixCalculator().calculate(**(CASE | invalid))


def test_synthetic_mcp_round_trip() -> None:
    answer = asyncio.run(read(RAW))
    assert answer["formula_version"] == "pulmonary-oxygen-mix-v1"
    a, b, c = answer["windows"]
    assert a["predicted_arterial_ml_dl"] == b["predicted_arterial_ml_dl"] == 18
    assert a["delivery_ml_min"] == 2 * b["delivery_ml_min"] == 720
    assert c["inferred_shunt_fraction"] is None and c["inverse_status"] == "unresolved_gradient"


def test_mcp_rejects_missing_and_incompatible_inputs() -> None:
    async def check() -> None:
        missing = {k: v for k, v in CASE.items() if k != "venous_ml_dl"}
        async with Client(MedicalCalculatorServer().mcp) as client:
            for data in (missing, CASE | {"shunt_fraction": 25}, CASE | {"basis": "unknown"}, CASE | {"venous_ml_dl": True}):
                packet = await client.call_tool("calculate", {"tool_id": "pulmonary_oxygen_mix", "params": data})
                reply = packet.structured_content
                assert reply and reply["success"] is False and reply.get("result") is None

    asyncio.run(check())
