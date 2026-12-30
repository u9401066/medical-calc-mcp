"""REST validation for the common hydraulic power calculator."""

from typing import Any


def test_hydraulic_power_rest(test_client: Any) -> None:
    endpoint = "/api/v1/calculate/hydraulic_power_window"
    valid = dict(
        pressure_edges_s=[0, 6, 12], flow_edges_s=[0, 6, 12], delta_pressure_mmhg=[90, 70], flow_l_min=[7, 3], basis="synchronized_same_site_piecewise_constant"
    )
    result = test_client.post(endpoint, json={"params": valid}).json()
    assert result["success"] and result["result"]["unit"] == "W" and result["result"]["value"] == 0.933256711905
    for patch in ({"basis": "unpaired"}, {"flow_edges_s": [0, 5, 12]}, {"flow_l_min": None}, {"flow_l_min": [7]}):
        bad = test_client.post(endpoint, json={"params": valid | patch}).json()
        assert not bad["success"] and bad["error"] and bad.get("result") is None
