"""The registered REST adapter must preserve content units and refuse invalid fractions."""

from typing import Any


def test_oxygen_mix_rest(test_client: Any) -> None:
    endpoint = "/api/v1/calculate/pulmonary_oxygen_mix"
    valid = dict(
        flow_l_min=4, shunt_fraction=0.25, capillary_ml_dl=20, venous_ml_dl=12, arterial_ml_dl=18, resolution_ml_dl=0.01, basis="synchronized_two_stream"
    )
    result = test_client.post(endpoint, json={"params": valid}).json()
    assert result["success"] and result["result"]["unit"] == "mL STPD/dL" and result["result"]["value"] == 18
    for patch in ({"basis": "other"}, {"shunt_fraction": 25}, {"resolution_ml_dl": None}, {"arterial_ml_dl": 0}):
        bad = test_client.post(endpoint, json={"params": valid | patch}).json()
        assert not bad["success"] and bad["error"] and bad.get("result") is None
