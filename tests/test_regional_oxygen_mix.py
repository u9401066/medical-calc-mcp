"""Compare equal mixture outputs from distinct bypass volumes and exchange limitations."""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from scripts.oxygen_mix_readback import read
from src.domain.services.calculators import CALCULATORS, RegionalOxygenMixCalculator
from src.domain.value_objects.units import Unit

RAW = Path("examples/regional-oxygen-mix.json").read_bytes()
LIMITED, BYPASS, BOTH = json.loads(RAW)


def calc(case: dict[str, Any] = BOTH, **updates: Any) -> dict[str, Any]:
    calculator = RegionalOxygenMixCalculator()
    assert calculator.metadata.validation_status == "needs_review" and type(calculator) in CALCULATORS
    result = calculator.calculate(**(case | updates))
    assert result.calculation_details and result.unit == Unit.ML_STPD_DL
    return {"predicted_arterial_ml_dl": result.value, **result.calculation_details}


def test_different_mechanisms_same_outlet_mcp():
    result = asyncio.run(read(RAW, regional=True))
    assert result["formula_version"] == "regional-oxygen-mix-v1"
    limited, bypass, both = result["windows"]
    assert limited["actual_bypass_fraction"] == 0 and bypass["actual_bypass_fraction"] == 0.125
    for row in [limited, bypass]:
        assert row["predicted_arterial_ml_dl"] == 19
        assert row["effective_shunt_fraction"] == 0.125
        assert row["oxygen_uptake_ml"] == 7
    # 75 mL at 20, 12.5 mL at 16 and 12.5 mL at 12. No second global bypass.
    assert both == {
        "predicted_arterial_ml_dl": 18.5,
        "flow_l_min": 4,
        "delivery_ml_min": 740,
        "oxygen_uptake_ml": 6.5,
        "actual_bypass_fraction": 0.125,
        "effective_shunt_fraction": 0.1875,
        "inverse_status": "identified",
        "regional_outlet_ml_dl": [20, 14],
    }


def test_permutation_and_volume_scaling():
    base = calc()
    reversed_beds = calc(bed_ml=[25, 75], bypass_fraction=[0.5, 0], capillary_ml_dl=[16, 20])
    assert reversed_beds == base | {"regional_outlet_ml_dl": [14, 20]}
    shorter = calc(seconds=0.75, bed_ml=[37.5, 12.5])
    assert shorter == base | {"oxygen_uptake_ml": 3.25}
    other_ref = calc(ideal_capillary_ml_dl=22)
    assert other_ref == base | {"effective_shunt_fraction": 0.35}


def test_degenerate_or_incompatible_reference_keeps_the_forward_balance():
    equal = calc(capillary_ml_dl=[12, 12], ideal_capillary_ml_dl=12.01)
    assert equal["effective_shunt_fraction"] is None and equal["inverse_status"] == "unresolved_gradient"
    assert equal["actual_bypass_fraction"] == 0.125
    reverse = calc(capillary_ml_dl=[11, 10])
    assert reverse["oxygen_uptake_ml"] == -1 and reverse["effective_shunt_fraction"] is None
    assert reverse["inverse_status"] == "incompatible_contents"


def test_absent_capillary_value_only_for_no_exchange():
    row = calc(bed_ml=[0, 25], bypass_fraction=[0, 1], capillary_ml_dl=[None, None])
    assert row["actual_bypass_fraction"] == row["effective_shunt_fraction"] == 1
    assert row["regional_outlet_ml_dl"] == [None, 12] and row["oxygen_uptake_ml"] == 0
    payload = [BOTH | {"bed_ml": [0, 25], "bypass_fraction": [0, 1], "capillary_ml_dl": [None, None]}]
    assert asyncio.run(read(json.dumps(payload).encode(), regional=True))["windows"] == [row]


@pytest.mark.parametrize(
    "patch",
    [
        {"basis": "unmatched"},
        {"venous_ml_dl": False},
        {"ideal_capillary_ml_dl": 98},
        {"seconds": 0},
        {"resolution_ml_dl": 0},
        {"bypass_fraction": [0, 1.1]},
        {"bypass_fraction": [True, 0]},
        {"capillary_ml_dl": [98, 21]},
        {"capillary_ml_dl": [None, 16]},
        {"capillary_ml_dl": [20]},
        {"bed_ml": [0, 0]},
        {"bed_ml": [-1, 3]},
        {"bed_ml": [float("nan"), 0]},
        {"bed_ml": [float("inf"), 5]},
        {"bed_ml": [1] * 33, "capillary_ml_dl": [12] * 33, "bypass_fraction": [0] * 33},
    ],
)
def test_reject_wrong_windows_and_units(patch):
    with pytest.raises(ValueError):
        calc(**patch)
