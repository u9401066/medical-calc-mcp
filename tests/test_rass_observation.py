"""A reported RASS, response to a stimulus and a delirium assessment are distinct."""

import json
from typing import Any

import pytest
from mcp import Client
from starlette.testclient import TestClient

from scripts.rass_observation import interpret
from src.domain.services.calculators.cam_icu import CamIcuCalculator
from src.domain.services.calculators.rass import RassCalculator
from src.infrastructure.api.server import app
from src.infrastructure.mcp.server import MedicalCalculatorServer


def test_shared_gate_does_not_call_negative_or_unable_from_minus_three() -> None:
    for score in range(-5, 5):
        recorded: Any = score
        result = RassCalculator().calculate(recorded)
        assert result.calculation_details and result.calculation_details["cam_icu_arousal_met"] is (score >= -3)
        positive_features = CamIcuCalculator().calculate(score, True, 3, disorganized_thinking_errors=2)
        negative_features = CamIcuCalculator().calculate(score, False, 0)
        assert positive_features.value == (1 if score >= -3 else -1)
        assert negative_features.value == (0 if score >= -3 else -1)
    moderate = RassCalculator().calculate(-3)
    assert moderate.interpretation.stage == "Moderate sedation"
    assert "cannot be performed" not in moderate.interpretation.detail
    assert all("-3 to -5" not in note for note in moderate.notes)


@pytest.mark.parametrize("value", [True, False, -6, 5, 0.5, -3.0, None, "-3"])
def test_invalid_rass_never_becomes_a_category(value: Any) -> None:
    with pytest.raises(ValueError, match="RASS"):
        RassCalculator().calculate(value)
    with pytest.raises(ValueError, match="RASS"):
        CamIcuCalculator().calculate(value, False, 0)


async def test_bounded_receipt_and_no_binary_or_scale_conversion() -> None:
    data = await interpret(b'{"rass_score":-3}')
    assert data["score"] == {"score": -3, "category": "Moderate sedation", "basis": "recorded_rass", "cam_icu_arousal_met": True}
    assert "12421743" in data["reference"]
    for raw in (b'{"rass_score":true}', b'{"rass_score":-3,"rass_score":0}', b'{"oaa_s":3}', b'{"rass_score":5}', b"null", b" " * 129):
        with pytest.raises(ValueError):
            await interpret(raw)


async def test_recorded_score_mcp_rest_parity() -> None:
    with TestClient(app) as http:
        async with Client(MedicalCalculatorServer().mcp) as client:
            for value in (True, -2.5, -3, -4):
                body = {"params": {"rass_score": value}}
                rest = http.post("/api/v1/calculate/rass", json=body).json()
                reply = (await client.call_tool("calculate", {**body, "tool_id": "rass"})).structured_content
                assert reply and reply["success"] is rest["success"] is (type(value) is int)
                if rest["success"]:
                    assert rest["result"]["component_scores"] == reply["component_scores"]
                    assert reply["component_scores"]["cam_icu_arousal_met"] is (value == -3)
                    assert "RASS -3 to -5" not in json.dumps(rest) + json.dumps(reply)
