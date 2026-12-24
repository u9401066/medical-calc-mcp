"""Check the REST boundary of the same registered Fick calculator."""

from typing import Any


def test_regional_fick_rest(test_client: Any) -> None:
    endpoint = "/api/v1/calculate/regional_fick_oxygen"
    valid = dict(flow_l_min=0.75, arterial_ml_dl=20, venous_ml_dl=14, basis="matched_regional_steady_state")
    request = test_client.post(endpoint, json={"params": valid})
    assert request.status_code == 200
    assert request.json()["success"] is True
    assert request.json()["result"]["value"] == 45
    assert request.json()["result"]["unit"] == "mL STPD/min"
    for invalid in ({"basis": "unsteady"}, {"flow_l_min": 0}, {"venous_ml_dl": 20.1}, {"venous_ml_dl": None}):
        rejected = test_client.post(endpoint, json={"params": valid | invalid})
        assert rejected.status_code == 200
        assert rejected.json()["success"] is False and rejected.json()["error"]
        assert rejected.json().get("result") is None
