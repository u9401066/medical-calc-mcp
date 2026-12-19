"""Boundary examples from Matics & Sanchez-Pinto 2017, Table 1 and footnotes."""

from typing import Any

import pytest
from mcp import Client
from starlette.testclient import TestClient

from src.domain.services.calculators import PediatricSOFACalculator
from src.infrastructure.api.server import app
from src.infrastructure.mcp.server import MedicalCalculatorServer

BASE: dict[str, Any] = {"age_group": "5-12y", "pao2_fio2_ratio": 400, "platelets": 150, "bilirubin": 0.5, "gcs_score": 15, "creatinine": 0.1}
CALCULATOR = PediatricSOFACalculator()


def _score(**changes: Any) -> dict[str, int]:
    result = CALCULATOR.calculate(**(BASE | changes))
    details = result.calculation_details
    assert details and result.value == sum(details["component_scores"].values())
    assert {"sepsis_criteria_met", "estimated_mortality"}.isdisjoint(details)
    assert details["next_step"].startswith("Review the 24-hour period")
    assert not result.interpretation.recommendations
    return dict(details["component_scores"])


@pytest.mark.parametrize(
    ("age", "pressure", "thresholds"),
    [
        ("0-1m", 46, (0.8, 1.0, 1.2, 1.6)),
        ("1-12m", 55, (0.3, 0.5, 0.8, 1.2)),
        ("1-2y", 60, (0.4, 0.6, 1.1, 1.5)),
        ("2-5y", 62, (0.6, 0.9, 1.6, 2.3)),
        ("5-12y", 65, (0.7, 1.1, 1.8, 2.6)),
        ("12-18y", 67, (1.0, 1.7, 2.9, 4.2)),
    ],
)
def test_age_specific_map_and_renal(age: str, pressure: int, thresholds: tuple[float, ...]) -> None:
    for points, threshold in enumerate(thresholds, 1):
        lower = _score(age_group=age, map_value=pressure - 0.1, creatinine=threshold - 0.01)
        equal = _score(age_group=age, map_value=pressure, creatinine=threshold)
        assert (lower["Renal"], equal["Renal"]) == (points - 1, points)
        assert (lower["Cardiovascular"], equal["Cardiovascular"]) == (1, 0)


def test_pf_retains_concurrent_support_and_missing_pressure_warns() -> None:
    for pf, points in [(400, 0), (399, 1), (300, 1), (299, 2), (200, 2), (199, 3), (100, 3), (99, 4)]:
        assert _score(pao2_fio2_ratio=pf, on_respiratory_support=True)["Respiratory"] == points
        assert _score(pao2_fio2_ratio=pf, on_respiratory_support=False)["Respiratory"] == min(2, points)
    result = CALCULATOR.calculate(**BASE)
    assert result.value == 0
    assert any("No MAP" in w for w in result.interpretation.warnings)


@pytest.mark.parametrize(
    ("drug", "dose", "score"),
    [
        ("dobutamine", 20, 2),
        ("dopamine", 5, 2),
        ("dopamine", 5.01, 3),
        ("dopamine", 15, 3),
        ("dopamine", 15.01, 4),
        ("epinephrine", 0.1, 3),
        ("epinephrine", 0.101, 4),
        ("norepinephrine", 0.1, 3),
        ("norepinephrine", 0.101, 4),
    ],
)
def test_one_hour_infusions(drug: str, dose: float, score: int) -> None:
    assert _score(map_value=60, vasopressor_type=drug, vasopressor_dose=dose, vasopressor_duration_hours=1)["Cardiovascular"] == score


def test_other_organ_cutoffs() -> None:
    at_twelve = CALCULATOR.calculate(**(BASE | {"bilirubin": 12.0}))
    assert any("12 mg/dL" in w for w in at_twelve.interpretation.warnings)
    cutoffs: list[tuple[str, str, list[tuple[float, int]]]] = [
        ("platelets", "Coagulation", [(150, 0), (149, 1), (100, 1), (99, 2), (50, 2), (49, 3), (20, 3), (19, 4)]),
        ("bilirubin", "Hepatic", [(1.1, 0), (1.2, 1), (1.9, 1), (2.0, 2), (5.9, 2), (6.0, 3), (11.9, 3), (12.0, 4)]),
        ("gcs_score", "Neurological", [(15, 0), (14, 1), (13, 1), (12, 2), (10, 2), (9, 3), (6, 3), (5, 4)]),
    ]
    for field, organ, pairs in cutoffs:
        for value, expected in pairs:
            assert _score(**{field: value})[organ] == expected


@pytest.mark.parametrize(
    "changes",
    [
        {"pao2_fio2_ratio": 199.9},
        {"on_respiratory_support": "false"},
        {"vasopressor_type": "dopamine"},
        {"vasopressor_dose": 3.0},
        {"vasopressor_type": "epinephrine", "vasopressor_dose": 0.2},
        {"vasopressor_type": "epinephrine", "vasopressor_dose": 0.2, "vasopressor_duration_hours": 0.99},
        {"vasopressor_type": "dopamine_high", "vasopressor_dose": 16, "vasopressor_duration_hours": 1},
        {"vasopressor_type": "dopamine", "vasopressor_dose": 0, "vasopressor_duration_hours": 1},
        {"vasopressor_type": "norepinephrine", "vasopressor_dose": True, "vasopressor_duration_hours": 1},
        {"map_value": False},
        {"bilirubin": float("inf")},
        {"gcs_score": 10.5},
        {"creatinine": -1},
        {"platelets": float("nan")},
    ],
)
def test_no_guessed_support_or_dose(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        _score(**changes)


async def test_psofa_published_thresholds_on_both_interfaces() -> None:
    params = BASE | {"age_group": "2-5y", "creatinine": 0.6, "vasopressor_type": "dopamine", "vasopressor_dose": 15.1, "vasopressor_duration_hours": 1}
    async with Client(MedicalCalculatorServer().mcp) as client:
        schema = (await client.call_tool("get_tool_schema", {"tool_id": "pediatric_sofa"})).structured_content
        assert schema and set(schema["required_params"]) == set(BASE)
        fields = schema["param_schemas"]
        assert fields["vasopressor_duration_hours"]["minimum"] == 1 and fields["vasopressor_dose"]["unit"] == "mcg/kg/min"
        with TestClient(app) as http:
            for request in [
                params,
                params | {"vasopressor_duration_hours": 0.1},
                params | {"pao2_fio2_ratio": 190},
                params | {"on_mechanical_ventilation": True},
            ]:
                mcp = (await client.call_tool("calculate", {"tool_id": "pediatric_sofa", "params": request})).structured_content
                rest = http.post("/api/v1/calculate/pediatric_sofa", json={"params": request}).json()
                assert mcp and mcp["success"] is rest["success"] is (request is params)
                if request is params:
                    assert mcp["result"] == rest["result"]["value"] == 5
                    assert mcp["component_scores"] == rest["result"]["component_scores"]
                    assert "estimated_mortality" not in mcp["component_scores"]
