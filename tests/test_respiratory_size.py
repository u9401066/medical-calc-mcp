"""Adult inch-equation anchors and readback through the two public transports."""

from typing import Any

import pytest
from mcp import Client
from starlette.testclient import TestClient

from scripts.respiratory_size import read_sizes
from src.domain.services.calculators.ideal_body_weight import IdealBodyWeightCalculator
from src.infrastructure.api.server import app
from src.infrastructure.mcp.server import MedicalCalculatorServer


@pytest.mark.parametrize(("height", "sex", "kg"), [(152.4, "female", 45.5), (152.4, "male", 50), (177.8, "male", 73), (149.86, "female", 43.2)])
def test_inch_anchors(height: float, sex: Any, kg: float) -> None:
    fields = IdealBodyWeightCalculator().calculate(height, sex).calculation_details
    assert fields and fields["predicted_body_weight_kg"] == pytest.approx(kg)
    assert fields["bmi_kg_per_m2"] is fields["delivered_ml_per_kg_pbw"] is None


@pytest.mark.parametrize(
    ("key", "bad"),
    [
        ("actual_weight_kg", float("inf")),
        ("actual_weight_kg", float("nan")),
        ("actual_weight_kg", 19),
        ("height_cm", float("nan")),
        ("height_cm", 100),
        ("sex", "other"),
        ("delivered_tidal_volume_ml", True),
        ("delivered_tidal_volume_ml", 0),
        ("delivered_tidal_volume_ml", -1),
        ("delivered_tidal_volume_ml", float("inf")),
        ("delivered_tidal_volume_ml", 10**400),
    ],
)
def test_reject_nonphysical_input(key: str, bad: Any) -> None:
    params: dict[str, Any] = {"height_cm": 100 if key == "height_cm" else 160, "sex": "female", key: bad}
    with pytest.raises(ValueError):
        IdealBodyWeightCalculator().calculate(**params)


async def test_grid_preserves_order_and_unrounded_denominator() -> None:
    data = await read_sizes(
        b'[{"height_cm":170,"sex":"male","actual_weight_kg":70,"delivered_tidal_volume_ml":400},'
        b'{"height_cm":170,"sex":"male","actual_weight_kg":110,"delivered_tidal_volume_ml":400}]'
    )
    a, b = data["score"]
    assert a["bmi_kg_per_m2"] < b["bmi_kg_per_m2"]
    # 50 + 23/10 * 880/127 = 8374/127 kg
    assert a["predicted_body_weight_kg"] == b["predicted_body_weight_kg"] == pytest.approx(8374 / 127)
    assert a["delivered_ml_per_kg_pbw"] == b["delivered_ml_per_kg_pbw"] == pytest.approx(50800 / 8374)
    for raw in (b"[]", b"{}", b'[{"height_cm":160,"height_cm":161,"sex":"male"}]', b'[{"height_cm":160,"sex":"male","peep":5}]', b" " * 8193):
        with pytest.raises(ValueError):
            await read_sizes(raw)


async def test_generic_mcp_and_rest_agree_on_measurement_and_rejections() -> None:
    with TestClient(app) as http:
        async with Client(MedicalCalculatorServer().mcp) as client:
            for vt in (340, None, True, -1):
                body = {"params": {"sex": "female", "height_cm": 165, "delivered_tidal_volume_ml": vt}}
                rest = http.post("/api/v1/calculate/ideal_body_weight", json=body).json()
                mcp = (await client.call_tool("calculate", {**body, "tool_id": "ideal_body_weight"})).structured_content
                assert mcp and mcp["success"] is rest["success"] is (vt is None or vt == 340)
                if rest["success"]:
                    assert mcp["component_scores"] == rest["result"]["component_scores"]
                    assert mcp["component_scores"]["delivered_tidal_volume_ml"] == vt
