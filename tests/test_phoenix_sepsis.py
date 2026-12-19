"""Synthetic first-day snapshots. Independent boundaries from the tables and author implementation."""

import math
from typing import Any

import pytest
from mcp import Client
from starlette.testclient import TestClient

from src.domain.services.calculators import PediatricSOFACalculator, PhoenixSepsisCalculator
from src.infrastructure.api.server import app
from src.infrastructure.mcp.server import MedicalCalculatorServer

CALCULATOR = PhoenixSepsisCalculator()
CONTEXT: dict[str, Any] = {
    "age_months": 36,
    "birth_hospitalization": False,
    "postconceptional_age_at_least_37_weeks": True,
    "suspected_infection": True,
}
OXYGEN: dict[str, Any] = {"respiratory_support": "invasive_mv", "fio2_fraction": 0.5}


def _score(*rows: dict[str, Any], **context: Any) -> dict[str, Any]:
    result = CALCULATOR.calculate(**(CONTEXT | context), observations=[{"hour": i, **row} for i, row in enumerate(rows)])
    details = result.calculation_details
    assert details and result.value == details["total_score"]
    return details


def test_eight_system_extension_is_not_a_sepsis_threshold() -> None:
    result = _score(dict(gcs=11, glucose_mg_dl=49, anc_per_ul=499, creatinine_mg_dl=0.6, total_bilirubin_mg_dl=4))
    assert (result["total_score"], result["phoenix8_score"]) == (0, 4)
    assert result["sepsis_criteria_met"] is result["septic_shock_criteria_met"] is False
    maximum = _score(
        dict(
            **OXYGEN,
            pao2_mmhg=49,
            lactate_mmol_l=11,
            map_mmhg=31,
            vasoactives=["dobutamine", "dopamine", "epinephrine"],
            platelets_billion_l=99,
            inr=1.31,
            d_dimer_mg_l_feu=3,
            fibrinogen_mg_dl=99,
            gcs=3,
            bilaterally_fixed_pupils=True,
            glucose_mg_dl=151,
            anc_per_ul=499,
            alc_per_ul=999,
            creatinine_mg_dl=0.6,
            total_bilirubin_mg_dl=4,
            alt_iu_l=103,
        )
    )
    assert (maximum["total_score"], maximum["phoenix8_score"]) == (13, 17)
    assert maximum["organ_scores"] == {
        "respiratory": 3,
        "cardiovascular": 6,
        "coagulation": 2,
        "neurologic": 2,
        "endocrine": 1,
        "immunologic": 1,
        "renal": 1,
        "hepatic": 1,
    }
    assert maximum["sepsis_criteria_met"] is maximum["septic_shock_criteria_met"] is True
    assert not maximum["missing_organs"]


@pytest.mark.parametrize(
    ("age", "low", "upper", "renal"),
    [
        (0, 17, 30, 0.8),
        (0.99, 17, 30, 0.8),
        (1, 25, 38, 0.3),
        (12, 31, 43, 0.4),
        (24, 32, 44, 0.6),
        (60, 36, 48, 0.7),
        (120, 36, 48, 0.7),
        (143.99, 36, 48, 0.7),
        (144, 38, 51, 1.0),
        (215.99, 38, 51, 1.0),
    ],
)
def test_map_and_creatinine_boundaries(age: float, low: int, upper: int, renal: float) -> None:
    for pressure, score in [(low - 1, 2), (low, 1), (upper, 1), (upper + 0.5, 1), (upper + 1, 0)]:
        organs = _score(dict(map_mmhg=pressure, creatinine_mg_dl=renal), age_months=age)["organ_scores"]
        assert organs["cardiovascular"] == score
        assert organs["renal"] == 1
    assert _score(dict(gcs=15, creatinine_mg_dl=renal - 0.001), age_months=age)["organ_scores"]["renal"] == 0


@pytest.mark.parametrize(
    ("field", "values"),
    [
        ("pao2_mmhg", [(100, 0), (99, 1), (50, 1), (49.75, 2), (25, 2), (24.75, 3)]),
        ("spo2_percent", [(73, 0), (72, 1), (55, 1), (54, 2), (37, 2), (36, 3)]),
    ],
)
def test_pf_sf_strict_boundaries_and_support(field: str, values: list[tuple[float, int]]) -> None:
    for value, score in values:
        for support in ["supplemental_oxygen", "high_flow", "non_invasive", "invasive_mv"]:
            row = {field: value, "fio2_fraction": 0.25, "respiratory_support": support}
            assert _score(row)["total_score"] == (score if support == "invasive_mv" else min(score, 1))
    assert _score({field: 20, "fio2_fraction": 0.21, "respiratory_support": "none"})["total_score"] == 0


def test_concurrent_pf_priority_and_missing_oxygenation() -> None:
    paired = _score(dict(**OXYGEN, pao2_mmhg=200, spo2_percent=70))
    assert paired["respiratory_basis"] == "P/F" and paired["total_score"] == 0
    assert _score(dict(**OXYGEN, spo2_percent=97))["total_score"] == 2
    ignored = _score(dict(**OXYGEN, spo2_percent=98, vasoactives=[]))
    assert ignored["total_score"] == 0 and ignored["excluded_spo2_over_97"] == 1
    assert "respiratory" in ignored["missing_organs"] and ignored["peak_hour"]["respiratory"] is None
    assert "cardiovascular" not in ignored["missing_organs"] and ignored["peak_hour"]["cardiovascular"] == 0
    assert "lactate_mmol_l" in ignored["unmeasured_fields"]
    # Raw input 29 / 0.29 = 100 exactly. Do not round before classification.
    assert _score({"respiratory_support": "invasive_mv", "pao2_mmhg": 29, "fio2_fraction": 0.29})["total_score"] == 2


def test_lactate_gcs_and_shock_require_their_own_evidence() -> None:
    assert [_score({"lactate_mmol_l": v})["total_score"] for v in (4.99, 5, 10.99, 11)] == [0, 1, 1, 2]
    assert [_score({"gcs": v})["total_score"] for v in (3, 10, 11, 14, 15)] == [1, 1, 0, 0, 0]
    no_cv = _score(dict(gcs=3, bilaterally_fixed_pupils=True))
    assert no_cv["total_score"] == 2 and no_cv["sepsis_criteria_met"] and no_cv["septic_shock_criteria_met"] is False
    assert _score(dict(vasoactives=["dobutamine"]))["septic_shock_criteria_met"] is False
    assert _score(dict(gcs=10, vasoactives=["dobutamine"]))["septic_shock_criteria_met"] is True
    no_infection = _score(dict(lactate_mmol_l=11), suspected_infection=False)
    assert no_infection["total_score"] == 2
    assert no_infection["sepsis_criteria_met"] is no_infection["septic_shock_criteria_met"] is None


def test_coagulation_cutoffs_and_extension_thresholds() -> None:
    controls = dict(platelets_billion_l=100, inr=1.3, d_dimer_mg_l_feu=2, fibrinogen_mg_dl=100)
    assert _score(controls)["total_score"] == 0
    for key, value in dict(platelets_billion_l=99, inr=1.301, d_dimer_mg_l_feu=2.01, fibrinogen_mg_dl=99.99).items():
        assert _score(controls | {key: value})["total_score"] == 1
    extras = dict(gcs=15, glucose_mg_dl=50, anc_per_ul=500, alc_per_ul=1000, alt_iu_l=102, total_bilirubin_mg_dl=3.99)
    assert _score(extras)["phoenix8_score"] == _score(extras | {"glucose_mg_dl": 150})["phoenix8_score"] == 0
    for key, value in dict(glucose_mg_dl=49.9, anc_per_ul=499, alc_per_ul=999, alt_iu_l=102.01, total_bilirubin_mg_dl=4).items():
        assert _score(extras | {key: value})["phoenix8_score"] == 1


def test_first_day_worst_per_organ_does_not_merge_different_hours_within_organ() -> None:
    score = _score(dict(hour=0, vasoactives=["dopamine"], platelets_billion_l=77), dict(hour=1.25, lactate_mmol_l=5, inr=1.8), dict(hour=24, gcs=9))
    assert score["total_score"] == 3
    assert score["organ_scores"]["cardiovascular"] == score["organ_scores"]["coagulation"] == 1
    assert score["peak_hour"]["cardiovascular"] == 0 and score["peak_hour"]["neurologic"] == 24


@pytest.mark.parametrize(
    "fields",
    [
        {"age_months": -1},
        {"age_months": 216},
        {"age_months": True},
        {"age_months": math.nan},
        {"birth_hospitalization": True},
        {"birth_hospitalization": 0},
        {"postconceptional_age_at_least_37_weeks": False},
        {"suspected_infection": 1},
        {"suspected_infection": None},
    ],
)
def test_scope_and_explicit_booleans(fields: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        _score(dict(gcs=10), **fields)


@pytest.mark.parametrize(
    "row",
    [
        {},
        {"hour": 24.1, "gcs": 13},
        {"hour": -1, "gcs": 10},
        {"hour": math.inf, "gcs": 11},
        {"gcs": True},
        {"gcs": 10.0},
        {"gcs": 16},
        {"gcs": 2},
        {"gcs": None},
        {"bilaterally_fixed_pupils": "false"},
        {"vasoactives": ["epinephrine", "epinephrine"]},
        {"vasoactives": ["phenylephrine"]},
        {"vasoactives": 2},
        {"pao2_mmhg": 90},
        {**OXYGEN, "spo2_percent": 98},
        {**OXYGEN, "spo2_percent": 100.2},
        {**OXYGEN, "spo2_percent": 0.9},
        {**OXYGEN, "fio2_fraction": 21, "pao2_mmhg": 100},
        {**OXYGEN, "respiratory_support": "none", "pao2_mmhg": 90},
        {"fio2_fraction": 0.7, "gcs": 10},
        {"map_mmhg": 0},
        {"lactate_mmol_l": 51},
        {"lactate_mmol_l": False},
        {"inr": math.inf},
        {"d_dimer_mg_l_ddu": 2, "gcs": 10},
        {"creatinine_mg_dl": 1.0},
        {"gcs": 15, "alc_per_ul": -1},
        {"gcs": 9, "platelets_billion_l": 10**400},
    ],
)
def test_invalid_observations_and_wrong_units(row: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        _score(row)


def test_empty_duplicate_or_backward_rows() -> None:
    with pytest.raises(ValueError):
        _score()
    for hour in (1, 2):
        with pytest.raises(ValueError):
            _score(dict(hour=2, gcs=15), dict(hour=hour, gcs=11))


def test_pediatric_sofa_has_no_standalone_infection_classification() -> None:
    psofa = PediatricSOFACalculator().calculate("5-12y", 80, 45, 6, 5, 2.2, on_respiratory_support=True)
    assert psofa.value and psofa.value > 2
    assert psofa.calculation_details and "sepsis_criteria_met" not in psofa.calculation_details
    assert psofa.interpretation.detail and "phoenix_sepsis" in psofa.interpretation.detail


async def test_units_discovery_and_transport_parity() -> None:
    params = {
        **CONTEXT,
        "observations": [dict(hour=2, spo2_percent=90, fio2_fraction=0.36, respiratory_support="non_invasive", lactate_mmol_l=5, glucose_mg_dl=40)],
    }
    async with Client(MedicalCalculatorServer().mcp) as client:
        search = await client.call_tool("discover", {"by": "keyword", "value": "Phoenix-8"})
        assert search.structured_content and "phoenix_sepsis" in {tool["tool_id"] for tool in search.structured_content["tools"]}
        response = await client.call_tool("get_tool_schema", {"tool_id": "phoenix_sepsis"})
        schema = response.structured_content
        assert schema and schema["formula_source_type"] == "original"
        assert set(schema["required_params"]) == set(params)
        fields = schema["param_schemas"]["observations"]["items"]["properties"]
        assert fields["d_dimer_mg_l_feu"]["unit"] == "mg/L FEU" and fields["anc_per_ul"]["unit"] == "cells/µL"
        batch = await client.call_tool("calculate_batch", {"calculations": [{"tool_id": "phoenix_sepsis", "params": params}]})
        assert batch.structured_content and batch.structured_content["all_success"]
        summary = batch.structured_content["results"][0]
        assert summary["result"] == 2 and "Phoenix-8 3/17" in summary["interpretation"]
        with TestClient(app) as http:
            for request in [
                params,
                params | {"age_years": 2},
                {k: v for k, v in params.items() if k != "suspected_infection"},
                params | {"observations": [dict(hour=1, gcs=True)]},
            ]:
                result = await client.call_tool("calculate", {"tool_id": "phoenix_sepsis", "params": request})
                mcp = result.structured_content
                rest = http.post("/api/v1/calculate/phoenix_sepsis", json={"params": request}).json()
                assert mcp and mcp["success"] is rest["success"] is (request is params)
                if request is not params:
                    assert rest["error"] and mcp["error"]
                    continue
                assert mcp["result"] == rest["result"]["value"] == 2
                assert mcp["component_scores"] == rest["result"]["component_scores"]
                assert mcp["component_scores"]["phoenix8_score"] == 3 and mcp["component_scores"]["septic_shock_criteria_met"]
                assert {r["pmid"] for r in mcp["references"]} == {"38245889", "38245897", "38966078"}
